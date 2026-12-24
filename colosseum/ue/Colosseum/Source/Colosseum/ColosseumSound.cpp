#include "ColosseumSound.h"

#include "AudioDevice.h"
#include "AudioDeviceManager.h"
#include "AudioMixerDevice.h"
#include "ColosseumArena.h"
#include "ColosseumTime.h"
#include "Components/AudioComponent.h"
#include "Engine/World.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Sound/ReverbEffect.h"
#include "Sound/SoundAttenuation.h"
#include "Sound/SoundSubmix.h"
#include "Sound/SoundWave.h"

namespace
{
	// Blender metres (blender/grid.py: long axis on X, arena floor at 0) to Unreal centimetres
	FVector Cm(double X, double Y, double Z) { return FVector(X, -Y, Z) * 100.0; }

	constexpr double ArenaA = 41.5, ArenaB = 24.0;   // the arena's half axes
	constexpr double OuterA = 94.0, OuterB = 77.9;   // the outer face's

	/** The point D metres out from the edge of an ellipse (half axes A, B) at parameter T, Blender metres. */
	FVector2D Offset(double A, double B, double T, double D)
	{
		const double Nx = B * FMath::Cos(T), Ny = A * FMath::Sin(T);
		const double K = FMath::Max(FMath::Sqrt(Nx * Nx + Ny * Ny), 1e-6);
		return FVector2D(A * FMath::Cos(T) + D * Nx / K, B * FMath::Sin(T) + D * Ny / K);
	}

	/** The seats' height D metres out from the arena's edge (grid.py TIERS and WALKS: row fronts). */
	double SeatZ(double D)
	{
		if (D < 5.2) return 4.0;
		if (D < 19.6) return FMath::Min(4.9 + (D - 5.2) / 0.72 * 0.44, 13.26);
		if (D < 21.8) return 13.26;
		if (D < 28.28) return FMath::Min(15.76 + (D - 21.8) / 0.72 * 0.54, 20.08);
		if (D < 30.1) return 20.08;
		return FMath::Min(21.16 + (D - 30.1) / 0.72 * 0.54, 24.4);
	}

	// Loudness of each kind of source, as a volume multiplier before distance (calibrated in renders/sound_*;
	// tools/sound_check.py)
	constexpr float MasterVol = 1.0f;    // all of it (the loudest, cheering near the box with roars, peaks about -3 dBFS)
	constexpr float MurmurVol = 1.1f;
	constexpr float CheerVol = 0.3f;
	constexpr float RoarVol = 0.45f;      // each of six emitters
	constexpr float ShoutVol = 3.0f;
	constexpr float ClashVol = 2.0f;
	constexpr float HeraldVol = 4.0f;
	constexpr float SaluteVol = 2.4f;    // each of four pairs
	constexpr float CityVol = 0.55f;
	constexpr float ModernVol = 0.5f;
	constexpr float RuinWindVol = 0.35f;
	constexpr float HighWindVol = 0.10f;
	constexpr float BirdVol = 0.5f;
	constexpr float GustVol = 0.7f;
	constexpr float FountainVol = 1.0f;   // the Meta Sudans's water, at its pool

	/** A 32-bit float wav. */
	bool WriteWav(const FString& Path, const Audio::FAlignedFloatBuffer& Samples, int32 Channels, int32 Rate)
	{
		TArray<uint8> Out;
		Out.Reserve(44 + Samples.Num() * 4);
		auto Tag = [&](const char* S) { Out.Append(reinterpret_cast<const uint8*>(S), 4); };
		auto U32 = [&](uint32 V) { Out.Append(reinterpret_cast<const uint8*>(&V), 4); };
		auto U16 = [&](uint16 V) { Out.Append(reinterpret_cast<const uint8*>(&V), 2); };
		const uint32 Bytes = Samples.Num() * 4;
		Tag("RIFF"); U32(36 + Bytes); Tag("WAVE");
		Tag("fmt "); U32(16); U16(3); U16(Channels); U32(Rate); U32(Rate * Channels * 4); U16(Channels * 4); U16(32);
		Tag("data"); U32(Bytes);
		Out.Append(reinterpret_cast<const uint8*>(Samples.GetData()), Bytes);
		return FFileHelper::SaveArrayToFile(Out, *Path);
	}
}

AColosseumSound::AColosseumSound()
{
	PrimaryActorTick.bCanEverTick = true;
	// after the arena has counted this tick's blows and the film has placed the camera
	PrimaryActorTick.TickGroup = TG_PostUpdateWork;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AColosseumSound::SetTime(AColosseumTime* InTime)
{
	Time = InTime;
}

void AColosseumSound::Log(const FString& What) const
{
	UE_CLOG(bLog, LogTemp, Display, TEXT("ColosseumSound %.3f: %s"), GetWorld()->GetTimeSeconds(), *What);
}

USoundWave* AColosseumSound::Load(const TCHAR* Name) const
{
	USoundWave* W = LoadObject<USoundWave>(nullptr, *FString::Printf(TEXT("/Game/Runtime/Sound/%s.%s"), Name, Name));
	UE_CLOG(!W, LogTemp, Warning, TEXT("ColosseumSound: no /Game/Runtime/Sound/%s (ue/build.sh sound)"), Name);
	return W;
}

USoundAttenuation* AColosseumSound::MakeAttenuation(float RefMetres, float FalloffMetres, float LpfNearMetres, float LpfFarMetres, float LpfFarHz,
	float OcclusionHz, float OcclusionGain, float SpreadMetres, float ReverbNear, float ReverbFar) const
{
	USoundAttenuation* A = NewObject<USoundAttenuation>(const_cast<AColosseumSound*>(this));
	FSoundAttenuationSettings& S = A->Attenuation;
	S.bAttenuate = true;
	S.bSpatialize = true;
	S.SpatializationAlgorithm = SPATIALIZATION_Default;     // panning by the listener's heading
	// the level falls as 1/r past the reference distance (inside it, full): gain = r0 / (r0 + x), x beyond r0
	S.AttenuationShape = EAttenuationShape::Sphere;
	S.AttenuationShapeExtents = FVector(RefMetres * 100.0f, 0.0f, 0.0f);
	S.FalloffDistance = FalloffMetres * 100.0f;
	S.DistanceAlgorithm = EAttenuationDistanceModel::Custom;
	FRichCurve* Curve = S.CustomAttenuationCurve.GetRichCurve();
	Curve->Reset();
	for (int32 i = 0; i <= 48; ++i)
	{
		const float X = i == 0 ? 0.0f : FMath::Pow(2.0f, -14.0f * (1.0f - (i - 1) / 47.0f));     // 2^-14 .. 1
		Curve->SetKeyInterpMode(Curve->AddKey(X, RefMetres / (RefMetres + X * FalloffMetres)), RCIM_Linear);
	}
	S.StereoSpread = SpreadMetres * 100.0f;
	// air absorption: a low-pass that closes with distance
	S.bAttenuateWithLPF = true;
	S.AbsorptionMethod = EAirAbsorptionMethod::Linear;
	S.bEnableLogFrequencyScaling = true;
	S.LPFRadiusMin = LpfNearMetres * 100.0f;
	S.LPFRadiusMax = LpfFarMetres * 100.0f;
	S.LPFFrequencyAtMin = 20000.0f;
	S.LPFFrequencyAtMax = LpfFarHz;
	// occlusion: a trace from the listener to the source through the building's collision (complex as simple)
	S.bEnableOcclusion = bOcclusion;
	S.OcclusionTraceChannel = ECC_Visibility;
	S.bUseComplexCollisionForOcclusion = true;
	S.OcclusionLowPassFilterFrequency = OcclusionHz;
	S.OcclusionVolumeAttenuation = OcclusionGain;
	S.OcclusionInterpolationTime = 0.35f;
	// the send to the room's reverb (UpdateRoom) grows with distance
	S.bEnableReverbSend = true;
	S.ReverbSendMethod = EReverbSendMethod::Linear;
	S.ReverbWetLevelMin = ReverbNear;
	S.ReverbWetLevelMax = ReverbFar;
	S.ReverbDistanceMin = RefMetres * 100.0f;
	S.ReverbDistanceMax = 15000.0f;
	S.bEnableListenerFocus = false;
	return A;
}

UReverbEffect* AColosseumSound::MakeReverb(float Decay, float RevGain, float ReflectionsGain, float ReflectionsDelay, float LateGain, float LateDelay,
	float Density, float Diffusion, float GainHF, float DecayHFRatio) const
{
	UReverbEffect* R = NewObject<UReverbEffect>(const_cast<AColosseumSound*>(this));
	R->DecayTime = Decay;
	R->Gain = RevGain;
	R->ReflectionsGain = ReflectionsGain;
	R->ReflectionsDelay = ReflectionsDelay;
	R->LateGain = LateGain;
	R->LateDelay = LateDelay;
	R->Density = Density;
	R->Diffusion = Diffusion;
	R->GainHF = GainHF;
	R->DecayHFRatio = DecayHFRatio;
	R->AirAbsorptionGainHF = 0.994f;
	return R;
}

UAudioComponent* AColosseumSound::MakeLoop(USoundWave* Sound, const FVector& Pos, USoundAttenuation* Att, float StartTime)
{
	if (!Sound)
	{
		return nullptr;
	}
	UAudioComponent* C = NewObject<UAudioComponent>(this);
	C->bAutoActivate = false;
	C->bAutoDestroy = false;
	C->bStopWhenOwnerDestroyed = true;
	C->SetSound(Sound);
	C->AttenuationSettings = Att;
	C->bAllowSpatialization = Att != nullptr;
	C->SetupAttachment(RootComponent);
	C->RegisterComponent();
	C->SetWorldLocation(Pos);
	C->SetVolumeMultiplier(0.001f);
	if (Sound->bLooping)
	{
		C->Play(StartTime);
		LoopStart.Add(C, StartTime);
	}
	return C;
}

void AColosseumSound::BeginPlay()
{
	Super::BeginPlay();
	const TCHAR* Cmd = FCommandLine::Get();
	FParse::Value(Cmd, TEXT("ColosseumSoundGain="), Gain);
	Gain *= MasterVol;
	int32 Occ = 1;
	FParse::Value(Cmd, TEXT("ColosseumSoundOcclusion="), Occ);
	bOcclusion = Occ != 0;
	bLog = FParse::Param(Cmd, TEXT("ColosseumSoundLog"));
	FString FilmFile;
	bFilm = FParse::Value(Cmd, TEXT("ColosseumFilm="), FilmFile);   // the film times the herald and the salute itself
	Rand.Initialize(130);
	if (!GetWorld()->GetAudioDevice())
	{
		UE_LOG(LogTemp, Display, TEXT("ColosseumSound: no audio device (-nosound), silent"));
		SetActorTickEnabled(false);
		return;
	}

	Murmur = Load(TEXT("crowd_murmur"));
	Cheer = Load(TEXT("crowd_cheer"));
	CityAncient = Load(TEXT("city_ancient"));
	CityModern = Load(TEXT("city_modern"));
	Wind = Load(TEXT("wind"));
	Birds = Load(TEXT("birds"));
	Gust = Load(TEXT("wind_gust"));
	Announcer = Load(TEXT("announcer"));
	SaluteVoices = Load(TEXT("salute"));
	for (const TCHAR* N : {TEXT("salute_1"), TEXT("salute_2"), TEXT("salute_3"), TEXT("salute_4")})
	{
		if (USoundWave* W = Load(N)) SaluteSolo.Add(W);
	}
	// clash_1 and clash_4 are 25 dB quieter than the others (peaks -28 dBFS): too soft to carry, left out
	for (const TCHAR* N : {TEXT("clash_2"), TEXT("clash_3"), TEXT("clash_5")})
	{
		if (USoundWave* W = Load(N)) Clashes.Add(W);
	}
	for (const TCHAR* N : {TEXT("crowd_roar_1"), TEXT("crowd_roar_2"), TEXT("crowd_roar_3")})
	{
		if (USoundWave* W = Load(N)) Roars.Add(W);
	}
	for (const TCHAR* N : {TEXT("call_habet"), TEXT("call_verbera"), TEXT("call_iugula"), TEXT("call_mitte")})
	{
		if (USoundWave* W = Load(N)) Calls.Add(W);
	}
	for (const TCHAR* N : {TEXT("SM_Crowd"), TEXT("SM_Voices"), TEXT("SM_Arena"), TEXT("SM_Ambience")})
	{
		Stems.Add(LoadObject<USoundSubmix>(nullptr, *FString::Printf(TEXT("/Game/Runtime/Sound/%s.%s"), N, N)));
	}

	//                         ref m  falloff  LPF near, far, Hz      occlusion Hz, gain  spread  reverb near, far
	CrowdAtt = MakeAttenuation(20.0f, 1500.0f, 30.0f, 600.0f, 2500.0f, 700.0f, 0.40f, 25.0f, 0.15f, 0.6f);
	VoiceAtt = MakeAttenuation(15.0f, 1200.0f, 30.0f, 400.0f, 3000.0f, 900.0f, 0.30f, 0.0f, 0.25f, 0.8f);
	ShoutAtt = MakeAttenuation(6.0f, 800.0f, 20.0f, 300.0f, 3000.0f, 900.0f, 0.30f, 2.0f, 0.25f, 0.8f);
	ClashAtt = MakeAttenuation(4.0f, 800.0f, 20.0f, 250.0f, 2500.0f, 600.0f, 0.25f, 0.0f, 0.2f, 0.8f);
	CityAtt = MakeAttenuation(40.0f, 1500.0f, 60.0f, 600.0f, 2500.0f, 500.0f, 0.25f, 40.0f, 0.1f, 0.4f);
	ModernAtt = MakeAttenuation(200.0f, 4000.0f, 300.0f, 1500.0f, 1500.0f, 800.0f, 0.5f, 80.0f, 0.05f, 0.3f);
	BirdAtt = MakeAttenuation(6.0f, 400.0f, 20.0f, 150.0f, 4000.0f, 1500.0f, 0.4f, 3.0f, 0.1f, 0.5f);

	// the rooms (UpdateRoom): decay, gain, early gain, early delay, late gain, late delay, density, diffusion, HF gain, HF decay
	// outside: almost dry; the cavea, open to the sky: a short, thin tail and a late slap off the far side;
	// a vaulted stone passage: a long, dense ring
	Rooms.Add(MakeReverb(0.6f, 0.10f, 0.15f, 0.05f, 0.3f, 0.05f, 0.5f, 0.5f, 0.8f, 0.7f));
	Rooms.Add(MakeReverb(1.1f, 0.22f, 0.9f, 0.25f, 0.5f, 0.06f, 0.35f, 0.4f, 0.75f, 0.65f));
	Rooms.Add(MakeReverb(2.6f, 0.55f, 1.2f, 0.012f, 1.6f, 0.02f, 1.0f, 0.95f, 0.65f, 0.55f));

	// the crowd: 12 wedges, two tiers (10 m out, the first maenianum; 27 m, the second), 1.5 m over the seats
	for (int32 Tier = 0; Tier < 2; ++Tier)
	{
		const double D = Tier == 0 ? 10.0 : 27.0;
		for (int32 k = 0; k < 12; ++k)
		{
			const double T = (k + 0.5 + 0.5 * Tier) * UE_DOUBLE_TWO_PI / 12.0;
			const FVector2D P = Offset(ArenaA, ArenaB, T, D);
			const FVector Pos = Cm(P.X, P.Y, SeatZ(D) + 1.5);
			CrowdPos.Add(Pos);
			CrowdAzimuth.Add(FMath::Atan2(Pos.Y, Pos.X));
			CrowdMurmur.Add(MakeLoop(Murmur, Pos, CrowdAtt, Rand.FRandRange(0.0f, 29.0f)));
			CrowdCheer.Add(MakeLoop(Cheer, Pos, CrowdAtt, Rand.FRandRange(0.0f, 29.0f)));
		}
	}
	// the ancient city: the piazza round the building (30 m out), the streets (about 250 m) and beyond (about 480 m)
	for (int32 k = 0; k < 6; ++k)
	{
		const double T = (k + 0.25) * UE_DOUBLE_TWO_PI / 6.0;
		const FVector2D P = Offset(OuterA, OuterB, T, 30.0);
		CityLoops.Add(MakeLoop(CityAncient, Cm(P.X, P.Y, 2.5), CityAtt, Rand.FRandRange(0.0f, 29.0f)));
		const double U = T + UE_DOUBLE_PI / 6.0;
		CityLoops.Add(MakeLoop(CityAncient, Cm(260.0 * FMath::Cos(U), 230.0 * FMath::Sin(U), 4.0), CityAtt, Rand.FRandRange(0.0f, 29.0f)));
	}
	for (int32 k = 0; k < 4; ++k)
	{
		const double T = (k + 0.5) * UE_DOUBLE_HALF_PI;
		CityLoops.Add(MakeLoop(CityAncient, Cm(480.0 * FMath::Cos(T), 450.0 * FMath::Sin(T), 4.0), CityAtt, Rand.FRandRange(0.0f, 29.0f)));
	}
	// today: traffic from the edges of the map, wind all round, a few birds
	for (int32 k = 0; k < 5; ++k)
	{
		const double T = (k + 0.3) * UE_DOUBLE_TWO_PI / 5.0;
		ModernLoops.Add(MakeLoop(CityModern, Cm(700.0 * FMath::Cos(T), 650.0 * FMath::Sin(T), 5.0), ModernAtt, Rand.FRandRange(0.0f, 29.0f)));
	}
	// two on the standing north wall's top, one on the broken inner ring to the south, two in trees on the piazza
	const FVector BirdPlaces[] = {Cm(-20.0, 77.0, 47.0), Cm(35.0, 72.0, 46.0), Cm(10.0, -58.0, 24.0), Cm(-130.0, -60.0, 9.0), Cm(140.0, -35.0, 9.0)};
	for (const FVector& P : BirdPlaces)
	{
		UAudioComponent* C = MakeLoop(Birds, P, BirdAtt, 0.0f);
		if (C)
		{
			C->Stop();    // sings only now and then (Tick)
		}
		BirdLoops.Add(C);
		BirdState.Add({Rand.FRandRange(2.0f, 14.0f), false});
	}
	// the Meta Sudans running (the past; blender/meta_sudans.py, Blender (-125.6, -59.1)): full within its pool
	// (8 m), falling as 1/r beyond, and faded to nothing between 25 and 50 m from its axis
	FountainAtt = MakeAttenuation(8.0f, 42.0f, 10.0f, 50.0f, 6000.0f, 1500.0f, 0.5f, 6.0f, 0.05f, 0.3f);
	// no occlusion: the source stands on the axis, inside the drum, and would be hidden from every side (the
	// water is all round it); behind the Colosseum's wall it is out of range anyway
	FountainAtt->Attenuation.bEnableOcclusion = false;
	{
		FRichCurve* Curve = FountainAtt->Attenuation.CustomAttenuationCurve.GetRichCurve();
		Curve->Reset();
		for (int32 i = 0; i <= 24; ++i)
		{
			const float D = 42.0f * i / 24.0f;     // metres beyond the pool's edge
			Curve->SetKeyInterpMode(Curve->AddKey(i / 24.0f, 8.0f / (8.0f + D) * FMath::Clamp((42.0f - D) / 25.0f, 0.0f, 1.0f)), RCIM_Linear);
		}
	}
	Fountain = MakeLoop(Load(TEXT("fountain")), Cm(-125.6, -59.1, 2.0), FountainAtt, 0.0f);
	RuinWind = MakeLoop(Wind, FVector::ZeroVector, nullptr, 3.0f);
	HighWind = MakeLoop(Wind, FVector::ZeroVector, nullptr, 17.0f);
	// the herald: on a speaker's platform against the podium wall, under the emperor's box (south, bay 60; the box
	// takes the podium itself to 5.15 m from the arena): Blender (0, -23, 3), his mouth 3 m over the sand
	if (Announcer)
	{
		Herald = NewObject<UAudioComponent>(this);
		Herald->bAutoActivate = false;
		Herald->bAutoDestroy = false;
		Herald->SetSound(Announcer);
		Herald->AttenuationSettings = VoiceAtt;
		Herald->SetupAttachment(RootComponent);
		Herald->RegisterComponent();
		Herald->SetWorldLocation(Cm(0.0, -23.0, 3.0));
	}
	UE_LOG(LogTemp, Display, TEXT("ColosseumSound: %d crowd emitters, %d city, %d modern, %d birds; occlusion %s"), CrowdPos.Num(), CityLoops.Num(),
		ModernLoops.Num(), BirdLoops.Num(), bOcclusion ? TEXT("on") : TEXT("off"));
}

UAudioComponent* AColosseumSound::PlayAt(USoundWave* Sound, const FVector& Pos, float Volume, USoundAttenuation* Att, EGroup Group, float StartTime)
{
	if (!Sound || !Heard(Group))
	{
		return nullptr;
	}
	UAudioComponent* C = Att ? UGameplayStatics::SpawnSoundAtLocation(this, Sound, Pos, FRotator::ZeroRotator, Volume * Gain, 1.0f, StartTime, Att)
		: UGameplayStatics::SpawnSound2D(this, Sound, Volume * Gain, 1.0f, StartTime);
	if (C)
	{
		Shots[uint8(Group)].Add(C);
	}
	return C;
}

void AColosseumSound::Schedule(float Delay, USoundWave* Sound, const FVector& Pos, float Volume, USoundAttenuation* Att, EGroup Group, float StartTime)
{
	FPending P;
	P.At = GetWorld()->GetTimeSeconds() + Delay;
	P.Sound = Sound;
	P.Pos = Pos;
	P.Volume = Volume;
	P.Attenuation = Att;
	P.Group = Group;
	P.StartTime = StartTime;
	Pending.Add(P);
}

bool AColosseumSound::Heard(EGroup Group) const
{
	const bool bPast = Time && Time->IsPast();
	switch (Group)
	{
	case EGroup::People: return bPast && Time->HasGhosts() && !bCutPeople;
	case EGroup::City: return bPast && !bCutPeople;
	default: return Time && !bPast && !bCutRuin;
	}
}

void AColosseumSound::Cut(EGroup Group, float FadeSeconds)
{
	for (const TWeakObjectPtr<UAudioComponent>& C : Shots[uint8(Group)])
	{
		if (C.IsValid() && C->IsPlaying())
		{
			C->FadeOut(FadeSeconds, 0.0f);
		}
	}
	Shots[uint8(Group)].Reset();
	Pending.RemoveAll([Group](const FPending& P) { return P.Group == Group; });
	if (Group == EGroup::People && Herald && Herald->IsPlaying())
	{
		Herald->FadeOut(FadeSeconds, 0.0f);
	}
	Log(FString::Printf(TEXT("cut group %d over %.2f s"), int32(Group), FadeSeconds));
}

FVector AColosseumSound::SeatToward(const FVector& Where, float Jitter)
{
	// a seat in the lower tiers on the side of the cavea nearest Where (Unreal cm)
	const double X = Where.X / 100.0, Y = -Where.Y / 100.0;
	const double T = FMath::Atan2(Y / ArenaB, X / ArenaA) + Rand.FRandRange(-Jitter, Jitter);
	const double D = Rand.FRandRange(6.0f, 16.0f);
	const FVector2D P = Offset(ArenaA, ArenaB, T, D);
	return Cm(P.X, P.Y, SeatZ(D) + 1.3);
}

void AColosseumSound::Clash(int32 Bout, bool bHit)
{
	if (!Arena || !Heard(EGroup::People) || Clashes.IsEmpty())
	{
		return;
	}
	const int32 Count = ++ClashCount;
	const FVector C = Arena->GetFightCentre(Bout) + FVector(0.0, 0.0, 120.0);
	PlayAt(Clashes[(Count + (bHit ? 1 : 0)) % Clashes.Num()], C, ClashVol * (bHit ? 1.1f : 1.0f), ClashAtt, EGroup::People);
	Log(FString::Printf(TEXT("%s, bout %d at %s"), bHit ? TEXT("hit") : TEXT("clash"), Bout, *C.ToString()));
	if (bHit)
	{
		Roar(C);
		if (!Calls.IsEmpty())
		{
			Schedule(0.7f, Calls[0], SeatToward(C, 0.3f), ShoutVol, ShoutAtt, EGroup::People);     // "Habet, hoc habet!"
		}
	}
	else if (Calls.Num() > 1 && Excite > 0.35f && Rand.FRand() < 0.45f)
	{
		Schedule(0.4f, Calls[1 + Rand.RandRange(0, Calls.Num() - 2)], SeatToward(C, 0.4f), ShoutVol * 0.8f, ShoutAtt, EGroup::People);
	}
}

void AColosseumSound::Roar(const FVector& Towards)
{
	// the crowd roars: from the three lower wedges facing Towards round the cavea and three upper ones between
	if (Roars.IsEmpty() || CrowdPos.Num() != 24 || !Heard(EGroup::People))
	{
		return;
	}
	const int32 Count = ++RoarCount;
	int32 Near = 0;
	for (int32 i = 1; i < 12; ++i)
	{
		Near = FVector::DistSquared(CrowdPos[i], Towards) < FVector::DistSquared(CrowdPos[Near], Towards) ? i : Near;
	}
	for (int32 j = 0; j < 6; ++j)
	{
		const int32 Emitter = j % 2 == 0 ? (Near + 2 * j) % 12 : 12 + (Near + 2 * j) % 12;
		Schedule(0.15f + 0.04f * j, Roars[(Count + j) % Roars.Num()], CrowdPos[Emitter], RoarVol, CrowdAtt, EGroup::People);
	}
}

void AColosseumSound::SaluteRoar()
{
	// the answer to the salute: every wedge of the cavea roars at once (each of the 24 emitters, a few hundredths of a
	// second apart), and again 2.5 s later, so the roar holds for some seven seconds before the bed takes it over
	if (Roars.IsEmpty() || CrowdPos.Num() != 24 || !Heard(EGroup::People))
	{
		return;
	}
	for (int32 i = 0; i < 24; ++i)
	{
		Schedule(0.03f * (i % 5), Roars[(i + RoarCount) % Roars.Num()], CrowdPos[i], RoarVol * 0.8f, CrowdAtt, EGroup::People);
		Schedule(2.5f + 0.04f * (i % 4), Roars[(i + RoarCount + 1) % Roars.Num()], CrowdPos[i], RoarVol * 0.55f, CrowdAtt, EGroup::People);
	}
	++RoarCount;
	Log(TEXT("the salute's roar"));
}

bool AColosseumSound::Announce()
{
	if (Arena)
	{
		Arena->HushCrowd();   // the herald calls the gladiators on: the crowd falls quiet until their salute is over
	}
	if (!Herald)
	{
		return false;
	}
	HeraldAt = GamesTime();
	HeraldEnds = HeraldAt + Announcer->GetDuration();
	if (!Heard(EGroup::People))
	{
		return false;
	}
	Herald->SetVolumeMultiplier(HeraldVol * Gain);
	Herald->Play(0.0f);
	Log(TEXT("the herald"));
	return true;
}

float AColosseumSound::GetHeraldSeconds() const
{
	return Announcer ? Announcer->GetDuration() : 0.0f;
}

bool AColosseumSound::IsHeraldSpeaking() const
{
	return Herald && Herald->IsPlaying() && GamesTime() < HeraldEnds;
}

void AColosseumSound::Salute()
{
	if (!Arena || !SaluteVoices)
	{
		return;
	}
	ShoutAt = GamesTime();
	Shout(0.0f);
	Arena->SaluteVoices(0.0f, SaluteLength(), SaluteWords(), 3);   // the weapons stay up until the shout is over
	Log(TEXT("the salute"));
}

void AColosseumSound::Shout(float From)
{
	// the eight in the line before the box, pair by pair, each a few hundredths of a second apart. Each pair has a
	// voice of its own: the one track of all four voices from every pair, 30 ms apart, made a comb echo (a buzz)
	const int32 Pairs = FMath::Min(Arena->GetNumBouts(), 4);
	const bool bSolo = SaluteSolo.Num() >= Pairs;
	for (int32 b = 0; b < Pairs; ++b)
	{
		Schedule(0.0f, bSolo ? SaluteSolo[b].Get() : SaluteVoices.Get(), Arena->GetFightCentre(b) + FVector(0.0, 0.0, 160.0), SaluteVol, VoiceAtt,
			EGroup::People, From + 0.03f * (3 - b));
	}
}

double AColosseumSound::GamesTime() const
{
	return Arena ? double(Arena->GetClock()) : GetWorld()->GetTimeSeconds();
}

void AColosseumSound::ResumeVoices()
{
	const double Now = GamesTime();
	if (Herald && HeraldAt >= 0.0 && Now >= HeraldAt && Now < HeraldEnds - 0.3)
	{
		Herald->SetVolumeMultiplier(HeraldVol * Gain);
		Herald->Play(float(Now - HeraldAt));
		Log(FString::Printf(TEXT("the herald goes on from %.2f s"), Now - HeraldAt));
	}
	if (ShoutAt >= 0.0 && Now >= ShoutAt && Now < ShoutAt + SaluteLength() - 0.3)
	{
		Shout(float(Now - ShoutAt));
		Log(FString::Printf(TEXT("the salute goes on from %.2f s"), Now - ShoutAt));
	}
}

void AColosseumSound::RunLoops(EGroup Group, bool bOn)
{
	if (bFilm || bLoopsOn[uint8(Group)] == bOn)
	{
		return;
	}
	bLoopsOn[uint8(Group)] = bOn;
	TArray<UAudioComponent*, TInlineAllocator<48>> Loops;
	switch (Group)
	{
	case EGroup::People:
		Loops.Append(CrowdMurmur);
		Loops.Append(CrowdCheer);
		break;
	case EGroup::City:
		Loops.Append(CityLoops);
		Loops.Add(Fountain);
		Loops.Add(HighWind);
		break;
	default:
		Loops.Append(ModernLoops);
		Loops.Add(RuinWind);
		break;
	}
	int32 Count = 0;
	for (UAudioComponent* C : Loops)
	{
		const float* Start = C ? LoopStart.Find(C) : nullptr;
		if (!Start)
		{
			continue;
		}
		++Count;
		if (bOn)
		{
			C->Play(float(FMath::Fmod(*Start + GetWorld()->GetTimeSeconds(), double(FMath::Max(C->Sound->GetDuration(), 0.1f)))));
		}
		else
		{
			C->Stop();
		}
	}
	Log(FString::Printf(TEXT("group %d: %d loops %s"), int32(Group), Count, bOn ? TEXT("started") : TEXT("stopped")));
}

namespace
{
	// the shout's takes, seconds from the start of each: where its stressed syllables fall (im-pe-RA-tor, mo-ri-TU-ri,
	// sa-LU-tant: the weapons' pumps start there, AColosseumArena::PumpOf) and where its last word ends; the line's
	// track, then salute_1 to salute_4 (read off the waveforms; tools/salute_shout.py prints them for its takes)
	const float SaluteTakes[5][4] = {{1.51f, 2.87f, 4.11f, 4.73f}, {1.45f, 2.84f, 3.93f, 4.62f}, {1.47f, 2.79f, 4.11f, 4.61f},
		{1.59f, 2.86f, 4.18f, 4.61f}, {1.30f, 2.78f, 4.01f, 4.60f}};
}

TArray<float> AColosseumSound::SaluteWords() const
{
	// each pair's take is started 0.03 s later into it the further it is down the line (Salute)
	const int32 Pairs = Arena ? FMath::Min(Arena->GetNumBouts(), 4) : 0;
	const bool bSolo = SaluteSolo.Num() >= Pairs;
	TArray<float> Out;
	for (int32 b = 0; b < Pairs; ++b)
	{
		for (int32 w = 0; w < 3; ++w)
		{
			Out.Add(FMath::Max(0.0f, SaluteTakes[bSolo ? 1 + b : 0][w] - 0.03f * (3 - b)));
		}
	}
	return Out;
}

float AColosseumSound::SaluteLength() const
{
	// to the end of the last word of the takes played
	const int32 Pairs = Arena ? FMath::Min(Arena->GetNumBouts(), 4) : 0;
	const bool bSolo = SaluteSolo.Num() >= Pairs;
	float Length = 0.0f;
	for (int32 b = 0; b < Pairs; ++b)
	{
		Length = FMath::Max(Length, SaluteTakes[bSolo ? 1 + b : 0][3] - 0.03f * (3 - b));
	}
	return Length;
}

void AColosseumSound::SetFilmClock(float Seconds)
{
	FilmClock = Seconds;
	if (!IsActorTickEnabled())
	{
		return;
	}
	Arena = Time ? Time->GetArena() : nullptr;
	if (!bAnnounced && Seconds >= FilmAnnouncerAt)
	{
		bAnnounced = true;
		Announce();
	}
	if (!bSaluted && Seconds >= FilmSaluteAt)
	{
		bSaluted = true;
		Salute();
	}
}

void AColosseumSound::UpdateRoom()
{
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || Rooms.Num() < 3)
	{
		return;
	}
	FVector L, Front, Right;
	PC->GetAudioListenerPosition(L, Front, Right);
	const double X = L.X / 100.0, Y = -L.Y / 100.0;
	const bool bInside = FMath::Square(X / OuterA) + FMath::Square(Y / OuterB) < 1.0;
	// under a vault or an arcade (anything solid within 15 m overhead; the awning has no collision): a passage
	FCollisionQueryParams Q(SCENE_QUERY_STAT(ColosseumRoom), true);
	Q.AddIgnoredActor(PC->GetPawn());
	FHitResult Hit;
	const bool bCovered = GetWorld()->LineTraceSingleByChannel(Hit, L, L + FVector(0.0, 0.0, 1500.0), ECC_Visibility, Q);
	const ERoom New = bCovered ? ERoom::Passage : bInside ? ERoom::Open : ERoom::Outside;
	if (New != Room)
	{
		Room = New;
		UGameplayStatics::ActivateReverbEffect(this, Rooms[uint8(New) - 1], TEXT("ColosseumRoom"), 1.0f, 1.0f, 0.6f);
		Log(FString::Printf(TEXT("room %s"), New == ERoom::Passage ? TEXT("passage") : New == ERoom::Open ? TEXT("open cavea") : TEXT("outside")));
	}
}

void AColosseumSound::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!Time)
	{
		return;
	}
	Arena = Time->GetArena();
	const double Now = GetWorld()->GetTimeSeconds();
	if (bFirstTick)
	{
		// the game user settings' audio quality level (32 voices by default, applied by the game mode after this
		// actor is spawned) would stop the quietest sources (the occluded city first): as many as the device has
		if (FAudioDevice* Device = GetWorld()->GetAudioDeviceRaw())
		{
			Device->SetMaxChannels(FMath::Min(128, Device->GetMaxSources()));
			UE_LOG(LogTemp, Display, TEXT("ColosseumSound: %d voices"), Device->GetMaxChannels());
		}
	}
	const bool bPast = Time->IsPast();
	const bool bSwitching = Time->IsSwitching();
	// (as it was in the last tick: the state and the ghosts can also change without a switch; the film goes by this one)
	const bool bWantedBefore[3] = {bFilm ? Heard(EGroup::People) : bWasHeard[0], bFilm ? Heard(EGroup::City) : bWasHeard[1],
		bFilm ? Heard(EGroup::Ruin) : bWasHeard[2]};

	// the switch: to the ruin, the people stop under a gust of wind; back to the past, the ruin's sounds go
	if (bSwitching && !bWasSwitching)
	{
		if (bPast)
		{
			bCutPeople = true;
			if (Gust)
			{
				// the gust rises 0.5 s into its file: start 0.3 s in, so it swells as the crowd goes
				UGameplayStatics::SpawnSound2D(this, Gust, GustVol * Gain, 1.0f, 0.3f);
			}
			Log(TEXT("switch to the ruin"));
		}
		else
		{
			bCutRuin = true;
			Log(TEXT("switch to the past"));
		}
	}
	if (!bSwitching)
	{
		bCutPeople = bCutRuin = false;
	}
	bWasSwitching = bSwitching;
	const EGroup Groups[3] = {EGroup::People, EGroup::City, EGroup::Ruin};
	const float FadeDown[3] = {0.5f, 0.9f, 0.9f};
	const float FadeUp[3] = {1.5f, 2.0f, 2.5f};
	for (int32 g = 0; g < 3; ++g)
	{
		const bool bWant = Heard(Groups[g]);
		if (bWantedBefore[g] && !bWant)
		{
			Cut(Groups[g], FadeDown[g]);
		}
		if (g == 0 && !bFilm && bWant && !bWantedBefore[g])
		{
			ResumeVoices();
		}
		bWasHeard[g] = bWant;
		Level[g] = FMath::Clamp(Level[g] + (bWant ? DeltaSeconds / FadeUp[g] : -DeltaSeconds / FadeDown[g]), 0.0f, 1.0f);
		RunLoops(Groups[g], Level[g] > 0.0f);
	}
	Shots[0].RemoveAll([](const TWeakObjectPtr<UAudioComponent>& C) { return !C.IsValid() || !C->IsPlaying(); });
	Shots[1].RemoveAll([](const TWeakObjectPtr<UAudioComponent>& C) { return !C.IsValid() || !C->IsPlaying(); });
	Shots[2].RemoveAll([](const TWeakObjectPtr<UAudioComponent>& C) { return !C.IsValid() || !C->IsPlaying(); });

	// the crowd bed: murmur to cheering with the excitement, louder where the wave of cheering is
	const float E = Arena ? Arena->GetExcitement() : 0.1f;
	Excite += (E - Excite) * (1.0f - FMath::Exp(-DeltaSeconds / 0.6f));
	// hushed from the herald's call until the gladiators' salute is over: the murmur alone, a further 9 dB down
	// (with the excitement settled, some 18 dB under the cheering bed; settling over 1.5 s); as the shout ends the
	// whole crowd roars at once, and the bed rises with it in 0.1 s
	const bool bHush = Arena && Arena->IsCrowdHushed();
	Hush += ((bHush ? 1.0f : 0.0f) - Hush) * (1.0f - FMath::Exp(-DeltaSeconds / (bHush ? 1.5f : 0.1f)));
	const int32 SaluteRoars = Arena ? Arena->GetSaluteRoars() : 0;
	if (SaluteRoars != SaluteRoarsHeard)
	{
		if (SaluteRoarsHeard >= 0)
		{
			SaluteRoar();
			Excite = E;
		}
		SaluteRoarsHeard = SaluteRoars;
	}
	const float Mix = FMath::Clamp((Excite - 0.15f) / 0.7f, 0.0f, 1.0f) * (1.0f - Hush);
	const float Bed = (0.45f + 0.55f * FMath::Clamp(Excite / 0.8f, 0.0f, 1.0f)) * Level[0] * Gain * FMath::Lerp(1.0f, 0.35f, Hush);
	LastBed = Bed / FMath::Max(Gain, 1e-3f);
	LastMix = Mix;
	const float WaveStrength = Arena ? Arena->GetWaveStrength() : 0.0f;
	const float WaveAngle = Arena ? Arena->GetWaveAngle() : 0.0f;
	for (int32 i = 0; i < CrowdPos.Num(); ++i)
	{
		const float Boost = 1.0f + 0.4f * WaveStrength * FMath::Pow(FMath::Max(0.0f, FMath::Cos(CrowdAzimuth[i] - WaveAngle)), 3.0f);
		if (CrowdMurmur[i]) CrowdMurmur[i]->SetVolumeMultiplier(FMath::Max(0.001f, MurmurVol * Bed * Boost * FMath::Sqrt(1.0f - Mix)));
		if (CrowdCheer[i]) CrowdCheer[i]->SetVolumeMultiplier(FMath::Max(0.001f, CheerVol * Bed * Boost * FMath::Sqrt(Mix)));
	}
	for (UAudioComponent* C : CityLoops)
	{
		if (C) C->SetVolumeMultiplier(FMath::Max(0.001f, CityVol * Level[1] * Gain));
	}
	if (Fountain)
	{
		Fountain->SetVolumeMultiplier(FMath::Max(0.001f, FountainVol * Level[1] * Gain));
	}
	FVector L = FVector::ZeroVector, Front, Right;
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		PC->GetAudioListenerPosition(L, Front, Right);
	}
	if (HighWind)
	{
		// high over the building, a little wind (the past; the ruin has its own)
		HighWind->SetVolumeMultiplier(FMath::Max(0.001f, HighWindVol * Level[1] * FMath::Clamp(float(L.Z) / 12000.0f, 0.0f, 1.0f) * Gain));
	}
	if (RuinWind)
	{
		RuinWind->SetVolumeMultiplier(FMath::Max(0.001f, RuinWindVol * Level[2] * Gain));
	}
	for (UAudioComponent* C : ModernLoops)
	{
		if (C) C->SetVolumeMultiplier(FMath::Max(0.001f, ModernVol * Level[2] * Gain));
	}
	// the birds: each sings for a few seconds, then is quiet for ten to thirty, so one or two are heard at a time
	for (int32 i = 0; i < BirdLoops.Num(); ++i)
	{
		UAudioComponent* C = BirdLoops[i];
		FBird& B = BirdState[i];
		if (!C)
		{
			continue;
		}
		C->SetVolumeMultiplier(FMath::Max(0.001f, BirdVol * Level[2] * Gain));
		if (Level[2] <= 0.01f)
		{
			if (B.bSinging)
			{
				C->FadeOut(0.5f, 0.0f);
				B.bSinging = false;
			}
			B.Next = FMath::Max(B.Next, Now + Rand.FRandRange(3.0f, 12.0f));
			continue;
		}
		if (Now >= B.Next)
		{
			if (!B.bSinging)
			{
				C->FadeIn(0.6f, 1.0f, Rand.FRandRange(0.0f, 26.0f));
				B.Next = Now + Rand.FRandRange(2.5f, 6.0f);
			}
			else
			{
				C->FadeOut(1.2f, 0.0f);
				B.Next = Now + Rand.FRandRange(10.0f, 28.0f);
			}
			B.bSinging = !B.bSinging;
		}
	}

	// the blows of each bout
	if (Arena)
	{
		const int32 N = Arena->GetNumBouts();
		LastClashes.SetNumZeroed(N);
		LastHits.SetNumZeroed(N);
		for (int32 b = 0; b < N; ++b)
		{
			const int32 C = Arena->GetBoutClashes(b), H = Arena->GetBoutHits(b);
			if (!bFirstTick)
			{
				for (int32 k = LastClashes[b]; k < C; ++k) Clash(b, false);
				for (int32 k = LastHits[b]; k < H; ++k) Clash(b, true);
			}
			LastClashes[b] = C;
			LastHits[b] = H;
		}
		if (!bFilm)
		{
			// the games' programme (the walk-through): the herald as the eight go back to the line (not on the
			// first cycle, which starts in it), the salute when the weapons go up, after the herald if he is
			// nearly done, else over him
			// (held, the arrival gives the cues: AColosseumArrival)
			const bool bSaluting = Arena->IsSaluting(), bRaised = Arena->IsSaluteRaised(), bCues = !Arena->IsProgrammeHeld();
			if (bCues && !bFirstTick && bSaluting && !bWasSaluting)
			{
				Announce();
			}
			if (bCues && !bFirstTick && bRaised && !bWasRaised)
			{
				const double Left = HeraldEnds - GamesTime();
				// (by the games' clock, not by whether he plays: he may just have been cut by a switch)
				const bool bSpeaks = HeraldAt >= 0.0 && Left > 0.0;
				if (bSpeaks && Left > 4.5)
				{
					Herald->FadeOut(1.5f, 0.0f);
					HeraldAt = -1.0;
				}
				// (the shout's "Ave!" as the weapons reach the top, 0.3 s after the cue)
				const float Delay = (bSpeaks && Left <= 4.5) ? float(Left) + 0.3f : 0.15f;
				if (SaluteVoices)
				{
					Arena->SaluteVoices(Delay, SaluteLength(), SaluteWords(), 3);   // (told now, so the weapons are not lowered before it starts)
				}
				SaluteDue = GamesTime() + Delay;
			}
			if (SaluteDue >= 0.0 && GamesTime() >= SaluteDue)
			{
				SaluteDue = -1.0;
				Salute();
			}
			bWasSaluting = bSaluting;
			bWasRaised = bRaised;
		}
	}
	for (int32 i = 0; i < Pending.Num();)
	{
		if (Pending[i].At <= Now + 1e-4)
		{
			const FPending P = Pending[i];
			Pending.RemoveAt(i);
			PlayAt(P.Sound, P.Pos, P.Volume, P.Attenuation, P.Group, P.StartTime);
		}
		else
		{
			++i;
		}
	}
	UpdateRoom();
	bFirstTick = false;
}

bool AColosseumSound::StartRecording()
{
	Audio::FMixerDevice* M = FAudioDeviceManager::GetAudioMixerDeviceFromWorldContext(this);
	if (!M)
	{
		UE_LOG(LogTemp, Warning, TEXT("ColosseumSound: no audio mixer device, nothing recorded (film.sh with FILM_SOUND=0?)"));
		return false;
	}
	M->StartRecording(nullptr, 600.0f);
	if (FParse::Param(FCommandLine::Get(), TEXT("ColosseumSoundStems")))
	{
		for (USoundSubmix* S : Stems)
		{
			// an unknown submix would restart the main recording
			if (S && M->GetSubmixInstance(S).IsValid())
			{
				M->StartRecording(S, 600.0f);
				bStems = true;
			}
			else
			{
				UE_LOG(LogTemp, Warning, TEXT("ColosseumSound: stem %s not registered, not recorded"), *GetNameSafe(S));
			}
		}
	}
	bRecording = true;
	UE_LOG(LogTemp, Display, TEXT("ColosseumSound: recording from %.4f s (%s)"), GetWorld()->GetTimeSeconds(),
		Audio::DeviceRenderModeToString(M->GetRenderMode()));
	return true;
}

bool AColosseumSound::StopRecording(const FString& Folder)
{
	Audio::FMixerDevice* M = FAudioDeviceManager::GetAudioMixerDeviceFromWorldContext(this);
	if (!M || !bRecording)
	{
		return false;
	}
	bRecording = false;
	auto Write = [&](USoundSubmix* S, const FString& Name)
	{
		float Channels = 0.0f, Rate = 0.0f;
		Audio::FAlignedFloatBuffer& B = M->StopRecording(S, Channels, Rate);
		float Peak = 0.0f;
		for (const float V : B)
		{
			Peak = FMath::Max(Peak, FMath::Abs(V));
		}
		const FString Path = Folder / Name;
		const bool bOk = Channels > 0 && WriteWav(Path, B, int32(Channels), int32(Rate));
		UE_LOG(LogTemp, Display, TEXT("ColosseumSound: %s %s, %.3f s, %d ch, %.0f Hz, peak %.1f dBFS"), bOk ? TEXT("wrote") : TEXT("could not write"), *Path,
			Channels > 0 ? B.Num() / Channels / Rate : 0.0f, int32(Channels), Rate, 20.0f * FMath::LogX(10.0f, FMath::Max(Peak, 1e-9f)));
		return bOk;
	};
	const bool bOk = Write(nullptr, TEXT("mix_ue.wav"));
	if (bStems)
	{
		const TCHAR* Names[] = {TEXT("stem_crowd.wav"), TEXT("stem_voices.wav"), TEXT("stem_arena.wav"), TEXT("stem_ambience.wav")};
		for (int32 i = 0; i < Stems.Num(); ++i)
		{
			if (Stems[i] && M->GetSubmixInstance(Stems[i]).IsValid())
			{
				Write(Stems[i], Names[i]);
			}
		}
	}
	return bOk;
}
