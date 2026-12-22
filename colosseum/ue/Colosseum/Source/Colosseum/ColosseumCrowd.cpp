#include "ColosseumCrowd.h"

#include "GroomAsset.h"
#include "GroomComponent.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMeshSocket.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

// crowd38 face test (-ColosseumCrowdFaceTest), registered at load so a view file's first "exec" lines find them
static TAutoConsoleVariable<int32> CVarCrowdFaces(TEXT("Colosseum.CrowdFaces"), -1,
	TEXT("crowd38 face test (-ColosseumCrowdFaceTest): 0 the figures' own heads, 1 grooms, 2 MetaHuman heads; -1 the command line's"));
static TAutoConsoleVariable<int32> CVarCrowdFig(TEXT("Colosseum.CrowdFig"), -1,
	TEXT("crowd38 face test (-ColosseumCrowdFaceTest): every near seat given this figure number; -1 their own"));

namespace
{
	constexpr int32 Wedges = 20;
	constexpr int32 Tiers = 5;
	constexpr int32 Shares = 3;
	constexpr int32 Kinds = 8;                // the old look's figures
	constexpr int32 Classes = 7;              // the full look's classes
	// a card's custom data: random, figure (old look: kind), yaw (radians), class (old look: tier), azimuth (radians),
	// size, how late the seat follows the mood (0-1), and the full look's drop (how much deeper the step below the
	// seat is than the figures' 0.44 m, in metres: the materials draw a seated figure's legs out to it), and the full
	// look's kept cheer + 1 of a seat near the camera (0: the card follows its own rule; AColosseumCrowd::UpdateKept)
	constexpr int32 CardFloats = 9;
	constexpr int32 KeptFloat = 8;
	constexpr int32 NearFloats = 6;           // a near figure's: random, class (old look: kind), weight, size, yaw (radians), drop
	// The full look: no two seats this close (cm) show the same figure, as far as the class's figures allow
	constexpr float SameFaceApart = 200.0f;
	constexpr float CellSize = 300.0f;
	constexpr float NearReach = 800.0f;

	FIntPoint CellOf(const FVector& P) { return FIntPoint(FMath::FloorToInt(P.X / CellSize), FMath::FloorToInt(P.Y / CellSize)); }

	int32 CheeringKind(int32 Kind) { return Kind == 6 ? 7 : (Kind == 0 ? 1 : 3); }

#if PLATFORM_WASM
	// The browser version reads its copies of the seat files from Content/WebData (tools/web_phys.py): the same bytes
	// with byte k of record i stored at k * records + i, which the pak's compression packs far tighter. Read
	// Content/WebData/<Name> into Bytes in the original record order; false if the copy is missing or does not fit.
	bool LoadWebRecords(TArray<uint8>& Bytes, const TCHAR* Name, int32 Stride)
	{
		TArray<uint8> Planes;
		if (Stride <= 0 || !FFileHelper::LoadFileToArray(Planes, *(FPaths::ProjectContentDir() / TEXT("WebData") / Name), FILEREAD_Silent)
			|| Planes.Num() % Stride != 0)
		{
			return false;
		}
		const int32 Records = Planes.Num() / Stride;
		Bytes.SetNumUninitialized(Planes.Num());
		for (int32 k = 0; k < Stride; ++k)
		{
			const uint8* Plane = Planes.GetData() + int64(k) * Records;
			for (int32 i = 0; i < Records; ++i)
			{
				Bytes[int64(i) * Stride + k] = Plane[i];
			}
		}
		return true;
	}
#endif

	struct FSeat
	{
		float X, Y, Z, Yaw, Tier, Random;
	};

	float Follow(float Shown, float Target, float Dt, float Seconds) { return Shown + (Target - Shown) * (1.0f - FMath::Exp(-Dt / Seconds)); }
}

AColosseumCrowd::AColosseumCrowd()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

int32 AColosseumCrowd::KindFor(float Random, int32 Tier)
{
	// 0 toga, 2 tunic, 4 hooded cloak, 5 standing at rest, 6 woman (seated kinds of crowd_figures.py)
	const float R = FMath::Frac(Random * 7.31f + 0.17f);
	switch (Tier)
	{
	case 0:  return R < 0.92f ? 0 : 2;                          // the podium and the first tier: senators and knights
	case 1:  return R < 0.50f ? 0 : (R < 0.82f ? 2 : 4);
	case 2:  return R < 0.15f ? 0 : (R < 0.65f ? 2 : 4);
	case 3:  return R < 0.88f ? 6 : 2;                          // the wooden gallery: the women
	default: return 5;                                          // standing room on the roof
	}
}

int32 AColosseumCrowd::ClassFor(float Random, int32 Tier, float Height)
{
	// The seating law (reference/audience.md): 0 senators on the podium's chairs, 1 knights in the first tier behind
	// them, 2 citizens in the toga in the second, with 3 men in the tunic and 4 the poor in dark cloaks more and more
	// towards the top, 5 the women in the wooden gallery, 6 standing room on its roof.
	const float R = FMath::Frac(Random * 7.31f + 0.17f);
	switch (Tier)
	{
	case 0:  return Height < 470.0f ? 0 : (R < 0.90f ? 1 : 2);
	case 1:  return R < 0.62f ? 2 : (R < 0.85f ? 3 : 4);
	case 2:  return R < 0.10f ? 2 : (R < 0.55f ? 3 : 4);
	case 3:  return R < 0.86f ? 5 : (R < 0.95f ? 3 : 4);
	default: return 6;
	}
}

float AColosseumCrowd::CheerOf(float Random, float Azimuth, float Lag, int32 Class) const
{
	// How much a spectator cheers now: the cards' rule (build_scene.py: crowd_material for the old look, CHEER_HLSL
	// for the full one, worked out the same way here). Each seat follows its own mix of the quick and the slow mood,
	// read a little late (Delay); how far it has risen is how long ago that mood passed its threshold, against its
	// own rise time (Rise). The mood runs straight between the samples (MoodAgo, MoodStep apart).
	const FMoodSample& M0 = MoodAgo[0];
	const float Threshold = FMath::Frac(Random * 31.7f);
	if (!bFull)
	{
		const float W = M0.Wave * FMath::Pow(FMath::Max(0.0f, FMath::Cos(Azimuth - M0.WaveAngle)), 10.0f);
		return FMath::Clamp((M0.Quick * 1.15f + W - Threshold) * 5.0f, 0.0f, 1.0f);
	}
	if (FMath::Frac(Random * 13.9f + 0.47f) < (Class == 0 ? 0.34f : 0.22f))
	{
		return 0.0f;                         // one in five keeps his seat whatever happens, of the senators one in three
	}
	const float Delay = MaxDelay * FMath::Frac(Random * 37.3f + 0.13f);
	const float Rise = 0.30f + 0.30f * FMath::Frac(Random * 59.1f + 0.71f);
	auto Mood = [&](int32 k)
	{
		const FMoodSample& M = MoodAgo[k];
		return (FMath::Lerp(M.Quick, M.Slow, Lag) - 0.1f) * 1.28f + M.Wave * FMath::Pow(FMath::Max(0.0f, FMath::Cos(Azimuth - M.WaveAngle)), 10.0f);
	};
	const float K = FMath::Clamp(Delay / MoodStep, 0.0f, MoodSamples - 1.001f);
	const int32 I = FMath::FloorToInt(K);
	float PrevAge = Delay;
	float PrevMood = FMath::Lerp(Mood(I), Mood(I + 1), K - I);
	const bool bAbove = PrevMood > Threshold;
	float Since = -1.0f;
	for (int32 k = 1; k < MoodSamples; ++k)
	{
		const float Age = k * MoodStep;
		if (Age <= PrevAge)
		{
			continue;
		}
		const float M = Mood(k);
		if ((M > Threshold) != bAbove)
		{
			Since = PrevAge + (Threshold - PrevMood) / (M - PrevMood) * (Age - PrevAge) - Delay;
			break;
		}
		PrevAge = Age;
		PrevMood = M;
	}
	if (Since < 0.0f)
	{
		return bAbove ? 1.0f : 0.0f;
	}
	const float Gone = FMath::Clamp(Since / Rise, 0.0f, 1.0f);
	return bAbove ? Gone : 1.0f - Gone;
}

void AColosseumCrowd::BeginPlay()
{
	Super::BeginPlay();
	// the film: the game mode sets the crowd's clock each frame (SetFilmClock), so the crowd ticks after it
	FString FilmFile;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilm="), FilmFile))
	{
		if (AGameModeBase* Mode = GetWorld()->GetAuthGameMode())
		{
			AddTickPrerequisiteActor(Mode);
		}
	}
	UStaticMesh* Card = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Runtime/CrowdCard.CrowdCard"));
	UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_Crowd.M_Crowd"));
	FString File = TEXT("seats.bin");
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumSeats="), File);   // another seat file, for stress tests
	TArray<uint8> Bytes;
#if PLATFORM_WASM
	const bool bRead = (File == TEXT("seats.bin") && LoadWebRecords(Bytes, TEXT("seats.bin"), sizeof(FSeat)))
		|| FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectContentDir() / TEXT("Data") / File));
#else
	const bool bRead = FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectContentDir() / TEXT("Data") / File));
#endif
	if (!Card || !Base || !bRead)
	{
		UE_LOG(LogTemp, Error, TEXT("Colosseum: crowd not built (card %d, material %d, seats %d)"), Card != nullptr, Base != nullptr, bRead);
		return;
	}
	// the full look's figures: "<number> <class>" a line, in the atlas's order
	TArray<FString> Lines;
	FiguresOfClass.SetNum(Classes);
	if (FFileHelper::LoadFileToStringArray(Lines, *(FPaths::ProjectContentDir() / TEXT("Data") / TEXT("crowd_figures.txt"))))
	{
		for (const FString& Line : Lines)
		{
			TArray<FString> W;
			if (Line.ParseIntoArrayWS(W) == 2)
			{
				const int32 Class = FMath::Clamp(FCString::Atoi(*W[1]), 0, Classes - 1);
				FiguresOfClass[Class].Add(FigureNumber.Num());
				FigureNumber.Add(FCString::Atoi(*W[0]));
				FigureClass.Add(Class);
			}
		}
	}
	bFull = FigureNumber.Num() > 0;
	if (bFull)
	{
		// knights and citizens wear the same toga: each of the two classes also draws on the other's figures, its own
		// counted twice (more faces in the lower tiers, where one sees them best)
		const TArray<int32> Knights = FiguresOfClass[1], Citizens = FiguresOfClass[2];
		FiguresOfClass[1].Append(Knights);
		FiguresOfClass[1].Append(Citizens);
		FiguresOfClass[2].Append(Citizens);
		FiguresOfClass[2].Append(Knights);
		// a class without a figure of its own borrows its neighbour's (a partial build)
		for (int32 c = 0; c < Classes; ++c)
		{
			for (int32 d = 1; FiguresOfClass[c].IsEmpty() && d < Classes; ++d)
			{
				for (int32 o : {c - d, c + d})
				{
					if (FiguresOfClass.IsValidIndex(o) && !FiguresOfClass[o].IsEmpty() && FiguresOfClass[c].IsEmpty())
					{
						FiguresOfClass[c] = FiguresOfClass[o];
					}
				}
			}
		}
	}
	Material = UMaterialInstanceDynamic::Create(Base, this);
	// -ColosseumCrowdGlow= / -ColosseumCrowdOpacity=: try the cards' look without a content build
	float Tune = 0.0f;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdGlow="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("Glow"), Tune);
	}
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdOpacity="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("Opacity"), Tune);
	}
	// -ColosseumCrowdLegs=0: the cards' legs left in the seat's stone before the hand-over, as before 2026-12-18 (crowd_look.py)
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdLegs="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("Legs"), Tune);
	}
	// -ColosseumCrowdCheer=<0-1>: the cards too held at that stage of the rise (stills of the rise, as the near figures)
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdCheer="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("HeldCheer"), Tune);
	}
	// -ColosseumCrowdWarp=0: a rising card's pictures not moved towards the figure's pose between them (crowd_look.py)
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdWarp="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("Warp"), Tune);
	}
	// -ColosseumCrowdSolid=: the full look's figures thinned to this share of their pixels (1: whole), cards and near figures
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdSolid="), Solid);
	Material->SetScalarParameterValue(TEXT("Solid"), Solid);
	const FSeat* Data = reinterpret_cast<const FSeat*>(Bytes.GetData());
	Seats = Bytes.Num() / sizeof(FSeat);
	// How the full look's audience really sits (tools/crowd_places.py): per seat a shift along the row and fore and
	// aft (cm), a turn (degrees) and whether the place is empty. -ColosseumCrowdGrid: everyone on his grid place.
	// Since 2026-12-18 also the drop of the tread under the feet (m), worked out there for each place (the front row
	// of the first tier stands on the podium's step, 0.60 m down); a file without it takes the drop by tier. Since
	// 2026-12-22 also the lift (m): how far the figure sits above its place's height (the senators on the podium's
	// bisellia, 0.44 m); a file without it lifts no one.
	struct FPlace
	{
		float Along, Fore, Turn, Empty, Drop, Lift;
	};
	TArray<uint8> PlaceBytes;
	const uint8* PlacesOf = nullptr;
	int32 PlaceStride = 0;
	if (bFull && !FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdGrid")) && File == TEXT("seats.bin")
#if PLATFORM_WASM
		&& ((LoadWebRecords(PlaceBytes, TEXT("crowd_places.bin"), 24) && PlaceBytes.Num() == Seats * 24)
			|| (LoadWebRecords(PlaceBytes, TEXT("crowd_places.bin"), 20) && PlaceBytes.Num() == Seats * 20)
			|| FFileHelper::LoadFileToArray(PlaceBytes, *(FPaths::ProjectContentDir() / TEXT("Data") / TEXT("crowd_places.bin")), FILEREAD_Silent))
#else
		&& FFileHelper::LoadFileToArray(PlaceBytes, *(FPaths::ProjectContentDir() / TEXT("Data") / TEXT("crowd_places.bin")), FILEREAD_Silent)
#endif
		&& (PlaceBytes.Num() == Seats * 24 || PlaceBytes.Num() == Seats * 20 || PlaceBytes.Num() == Seats * 16))
	{
		PlacesOf = PlaceBytes.GetData();
		PlaceStride = PlaceBytes.Num() / Seats;
	}

	const int32 NumGroups = Wedges * Tiers * Shares;
	TArray<TArray<FTransform>> Places;
	TArray<TArray<float>> Custom;
	Places.SetNum(NumGroups);
	Custom.SetNum(NumGroups);
	for (int32 i = 0; i < Seats; ++i)
	{
		const FSeat& S = Data[i];
		const float Azimuth = FMath::Atan2(S.Y, S.X);
		const float Turn = (Azimuth + UE_PI) / UE_TWO_PI;
		const int32 Tier = FMath::Clamp(FMath::RoundToInt(S.Tier), 0, Tiers - 1);
		const float ShareRandom = FMath::Frac(S.Random * 91.7f + 0.33f);
		const int32 Share = ShareRandom < 0.5f ? 0 : (ShareRandom < 0.75f ? 1 : 2);
		const int32 Group = (FMath::Min(FMath::FloorToInt(Turn * Wedges), Wedges - 1) * Tiers + Tier) * Shares + Share;
		const float Size = 0.92f + 0.16f * FMath::Frac(S.Random * 17.0f);
		// the upper tiers hear and see a blow a little later, and everyone in his own time
		const float Lag = FMath::Clamp(0.10f + 0.60f * FMath::Frac(S.Random * 23.7f) + 0.07f * Tier, 0.0f, 1.0f);
		int32 Kind = KindFor(S.Random, Tier), Class = Tier;
		float Yaw = S.Yaw;
		FVector Pos(S.X, S.Y, S.Z);
		bool bMirror = false;
		float Drop = 0.0f;
		if (bFull)
		{
			Class = ClassFor(S.Random, Tier, S.Z);
			// the rows of the second and third tiers rise 0.54 m, the gallery's 0.40 (blender/grid.py), the figures' legs 0.44
			Drop = (Tier == 1 || Tier == 2) ? 0.10f : (Tier == 3 ? -0.04f : 0.0f);
			// half of those not in a toga are their figure's mirror image (the materials' rule; a toga lies over the left shoulder only)
			bMirror = Class > 2 && FMath::Frac(S.Random * 5.37f + 0.11f) > 0.5f;
			if (PlacesOf)
			{
				FPlace P{0.0f, 0.0f, 0.0f, 0.0f, Drop, 0.0f};
				FMemory::Memcpy(&P, PlacesOf + i * PlaceStride, PlaceStride);
				Drop = P.Drop;
				Pos.Z += P.Lift * 100.0f;
				if (P.Empty > 0.5f)
				{
					continue;                    // an empty place, at every quality
				}
				const float C = FMath::Cos(FMath::DegreesToRadians(S.Yaw)), Sn = FMath::Sin(FMath::DegreesToRadians(S.Yaw));
				Pos += FVector(Sn, -C, 0.0f) * P.Along + FVector(C, Sn, 0.0f) * P.Fore;      // to the figure's left, and towards the arena
				Yaw += P.Turn;
			}
		}
		if (bFull)
		{
			// The figure: the seat's own pick from its class, unless a seat close by (placed before it) already shows
			// that figure; then the next of the class that none close by shows, or failing that the one shown
			// farthest away. A row of ten heads seen from the next row has no face twice.
			const TArray<int32>& Of = FiguresOfClass[Class];
			const int32 Start = FMath::Min(FMath::FloorToInt(FMath::Frac(S.Random * 113.3f + 0.61f) * Of.Num()), Of.Num() - 1);
			TMap<int32, float> Nearest;
			const FIntPoint Here = CellOf(Pos);
			for (int32 dx = -1; dx <= 1; ++dx)
			{
				for (int32 dy = -1; dy <= 1; ++dy)
				{
					if (const TArray<int32>* Cell = SeatCells.Find(Here + FIntPoint(dx, dy)))
					{
						for (int32 j : *Cell)
						{
							const float D = FVector::Dist(AllSeats[j].Pos, Pos);
							if (D < SameFaceApart)
							{
								float& N = Nearest.FindOrAdd(AllSeats[j].Kind, D);
								N = FMath::Min(N, D);
							}
						}
					}
				}
			}
			Kind = Of[Start];
			float Best = -1.0f;
			for (int32 k = 0; k < Of.Num(); ++k)
			{
				const int32 Candidate = Of[(Start + k) % Of.Num()];
				const float* N = Nearest.Find(Candidate);
				const float Apart = N ? *N : SameFaceApart * 10.0f;
				if (Apart > Best)
				{
					Best = Apart;
					Kind = Candidate;
				}
				if (!N)
				{
					break;
				}
			}
		}
		Places[Group].Emplace(FRotator(0.0f, Yaw, 0.0f), Pos, FVector(Size));
		Custom[Group].Append({S.Random, static_cast<float>(Kind), FMath::DegreesToRadians(Yaw), static_cast<float>(Class), Azimuth, Size, Lag, Drop, 0.0f});
		SeatCells.FindOrAdd(CellOf(Pos)).Add(AllSeats.Num());
		AllSeats.Add({Pos, Yaw, S.Random, Azimuth, Size, Lag, Kind, Share, Class, bMirror, Drop});
		AllSeats.Last().Group = Group;                // the group's number for now: its component's index below
		AllSeats.Last().Instance = Places[Group].Num() - 1;
	}
	TArray<int32> GroupIndex;
	GroupIndex.Init(-1, NumGroups);
	for (int32 g = 0; g < NumGroups; ++g)
	{
		if (Places[g].IsEmpty())
		{
			continue;
		}
		GroupIndex[g] = Groups.Num();
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetupAttachment(RootComponent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Card);
		C->SetMaterial(0, Material);
		C->NumCustomDataFloats = CardFloats;
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDynamicIndirectLighting = false;
		C->bAffectDistanceFieldLighting = false;
		C->bVisibleInRayTracing = false;
		C->bReceivesDecals = false;
		C->SetVisibility(false);
		C->RegisterComponent();
		C->AddInstances(Places[g], false, true);
		for (int32 i = 0; i < Places[g].Num(); ++i)
		{
			C->SetCustomData(i, MakeArrayView(&Custom[g][i * CardFloats], CardFloats), false);
		}
		C->MarkRenderStateDirty();
		Groups.Add(C);
		GroupShare.Add(g % Shares);
	}
	for (FNearSeat& S : AllSeats)
	{
		S.Group = GroupIndex[S.Group];
	}
	if (UMaterialInterface* NearBase = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_NearGhost.M_NearGhost")))
	{
		if (bFull)
		{
			BuildNearFull(NearBase);
		}
		else
		{
			NearMaterials.Add(UMaterialInstanceDynamic::Create(NearBase, this));
			BuildNearOld();
		}
	}
	UE_LOG(LogTemp, Log, TEXT("Colosseum: crowd of %d in %d groups, %s look, %d figures, %d near meshes"), Seats, Groups.Num(),
		bFull ? TEXT("full") : TEXT("old"), bFull ? FigureNumber.Num() : Kinds, NearKinds.Num());
	ApplyVisibility();
}

namespace
{
	UInstancedStaticMeshComponent* NearComponent(AActor* Owner, UStaticMesh* Mesh, UMaterialInterface* Mat)
	{
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(Owner);
		C->SetupAttachment(Owner->GetRootComponent());
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Mesh);
		C->SetMaterial(0, Mat);
		C->NumCustomDataFloats = NearFloats;
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDynamicIndirectLighting = false;
		C->bAffectDistanceFieldLighting = false;
		C->bVisibleInRayTracing = false;
		C->bReceivesDecals = false;
		return C;
	}
}

void AColosseumCrowd::BuildNearOld()
{
	for (int32 k = 0; k < Kinds; ++k)
	{
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Runtime/Ghost%d.Ghost%d"), k, k));
		if (!Mesh)
		{
			UE_LOG(LogTemp, Error, TEXT("Colosseum: near ghost %d missing"), k);
			NearKinds.Reset();
			break;
		}
		UInstancedStaticMeshComponent* C = NearComponent(this, Mesh, NearMaterials[0]);
		C->RegisterComponent();
		NearKinds.Add(C);
	}
}

void AColosseumCrowd::BuildNearFull(UMaterialInterface* Base)
{
	// the skin's fine relief and the heads at full detail (tools/crowd_heads.py), for the front rows' faces at a metre or
	// two and through the zoom; the Mac only (the web's paks leave them out: WasmPakFileRules.ini), and
	// -ColosseumCrowdPlainHeads: not, to compare
#if PLATFORM_WASM
	const bool bHeads = false;
#else
	const bool bHeads = !FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdPlainHeads"));
#endif
	UTexture* Detail = bHeads ? LoadObject<UTexture>(nullptr, TEXT("/Game/Runtime/Crowd/skin_detail.skin_detail"), nullptr, LOAD_NoWarn | LOAD_Quiet) : nullptr;
	bool bFaceTest = false;
#if !PLATFORM_WASM
	// strand grooms on the nearest seats by default on the Mac (the user's option 2, 2026-12-22; -ColosseumCrowdNoGrooms
	// without); MetaHuman heads only with -ColosseumCrowdMHHeads, and their assets are not cooked (DefaultGame.ini)
	bGrooms = !FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdNoGrooms"));
	bMHHeads = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdMHHeads"));
	bFaceTest = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdFaceTest"));
	bGrooms = bGrooms || bMHHeads;
#endif
	FigureGrooms.Init(nullptr, FigureNumber.Num());
	FigureGroomsPlain.Init(nullptr, FigureNumber.Num());
	FigureGroomsMH.Init(nullptr, FigureNumber.Num());
	FigureHeads.Init(nullptr, FigureNumber.Num());
	for (int32 f = 0; f < FigureNumber.Num(); ++f)
	{
		FVector CutP(0.0, 0.0, 1.0e6), CutN(0.0, 0.0, 1.0);
		if (bGrooms || bFaceTest)
		{
			FigureGroomsPlain[f] = LoadObject<UGroomAsset>(nullptr, *FString::Printf(TEXT("/Game/Runtime/Grooms/GR_Fig%02d.GR_Fig%02d"), FigureNumber[f], FigureNumber[f]),
				nullptr, LOAD_NoWarn | LOAD_Quiet);
		}
		if (bMHHeads || bFaceTest)
		{
			const int32 Nf = FigureNumber[f];
			FigureGroomsMH[f] = LoadObject<UGroomAsset>(nullptr, *FString::Printf(TEXT("/Game/Runtime/MHHeads/GR_MHFig%02d.GR_MHFig%02d"), Nf, Nf), nullptr, LOAD_NoWarn | LOAD_Quiet);
			FigureHeads[f] = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Runtime/MHHeads/SM_Fig%02d_MH.SM_Fig%02d_MH"), Nf, Nf), nullptr, LOAD_NoWarn | LOAD_Quiet);
			const UStaticMeshSocket* SP = FigureHeads[f] ? FigureHeads[f]->FindSocket(TEXT("Cut")) : nullptr;
			const UStaticMeshSocket* SN = FigureHeads[f] ? FigureHeads[f]->FindSocket(TEXT("CutN")) : nullptr;
			if (SP && SN)
			{
				CutP = SP->RelativeLocation;
				CutN = (SN->RelativeLocation - SP->RelativeLocation).GetSafeNormal();
			}
			else
			{
				FigureHeads[f] = nullptr;
			}
		}
		FigureGrooms[f] = bMHHeads ? FigureGroomsMH[f] : FigureGroomsPlain[f];
		const FString HeadName = FString::Printf(TEXT("/Game/Runtime/Crowd/Fig%02d_H.Fig%02d_H"), FigureNumber[f], FigureNumber[f]);
		UTexture* Head = bHeads ? LoadObject<UTexture>(nullptr, *HeadName, nullptr, LOAD_NoWarn | LOAD_Quiet) : nullptr;
		for (int32 State = 0; State < 2; ++State)
		{
			const FString Name = FString::Printf(TEXT("/Game/Runtime/Crowd/Fig%02d_%d"), FigureNumber[f], State);
			UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *(Name + TEXT(".") + FPaths::GetBaseFilename(Name)));
			// the figure's texture for both states (the MakeHuman figures, whose normals are the mesh's), or failing
			// that one of the state's own with its normals (the figures before them)
			const FString Shared = FString::Printf(TEXT("/Game/Runtime/Crowd/Fig%02d_C.Fig%02d_C"), FigureNumber[f], FigureNumber[f]);
			UTexture* Colour = LoadObject<UTexture>(nullptr, *Shared, nullptr, LOAD_NoWarn | LOAD_Quiet);
			UTexture* Normal = nullptr;
			if (!Colour)
			{
				Colour = LoadObject<UTexture>(nullptr, *(Name + TEXT("_C.") + FPaths::GetBaseFilename(Name) + TEXT("_C")), nullptr, LOAD_NoWarn | LOAD_Quiet);
				Normal = LoadObject<UTexture>(nullptr, *(Name + TEXT("_N.") + FPaths::GetBaseFilename(Name) + TEXT("_N")), nullptr, LOAD_NoWarn | LOAD_Quiet);
			}
			if (!Mesh || !Colour)
			{
				UE_LOG(LogTemp, Error, TEXT("Colosseum: near figure %s missing (mesh %d, colour %d)"), *Name, Mesh != nullptr, Colour != nullptr);
				NearKinds.Reset();
				NearMaterials.Reset();
				return;
			}
			UMaterialInstanceDynamic* M = UMaterialInstanceDynamic::Create(Base, this);
			M->SetTextureParameterValue(TEXT("Colour"), Colour);
			M->SetVectorParameterValue(TEXT("CutP"), FLinearColor(CutP));
			M->SetVectorParameterValue(TEXT("CutN"), FLinearColor(CutN));
			if (Normal)
			{
				M->SetTextureParameterValue(TEXT("Normal"), Normal);
			}
			if (Head)
			{
				M->SetTextureParameterValue(TEXT("Head"), Head);
				M->SetScalarParameterValue(TEXT("HeadOn"), 1.0f);
			}
			if (Detail)
			{
				M->SetTextureParameterValue(TEXT("SkinDetail"), Detail);
				M->SetScalarParameterValue(TEXT("DetailOn"), 1.0f);
			}
			M->SetScalarParameterValue(TEXT("State"), State);
			M->SetScalarParameterValue(TEXT("Solid"), Solid);
			NearMaterials.Add(M);
			UInstancedStaticMeshComponent* C = NearComponent(this, Mesh, M);
			// real figures sit in the scene's light: the near ones throw shadows (-ColosseumCrowdNoShadow: not, to measure)
			C->SetCastShadow(!FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdNoShadow")));
			C->RegisterComponent();
			NearKinds.Add(C);
		}
	}
	FigureRestKind.Init(-1, FigureNumber.Num());
	for (int32 f = 0; f < FigureNumber.Num() && (bMHHeads || bFaceTest); ++f)
	{
		UStaticMesh* Draped = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Runtime/MHHeads/SM_Fig%02d_Rest.SM_Fig%02d_Rest"),
			FigureNumber[f], FigureNumber[f]), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (Draped && FigureHeads[f] && NearMaterials.IsValidIndex(f * 2))
		{
			UInstancedStaticMeshComponent* C = NearComponent(this, Draped, NearMaterials[f * 2]);
			C->SetCastShadow(!FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdNoShadow")));
			C->RegisterComponent();
			FigureRestKind[f] = NearKinds.Add(C);
		}
	}
}

void AColosseumCrowd::ApplyVisibility()
{
	for (int32 i = 0; i < Groups.Num(); ++i)
	{
		Groups[i]->SetVisibility(bShown && GroupShare[i] < Quality);
	}
	for (UInstancedStaticMeshComponent* C : NearKinds)
	{
		C->SetVisibility(bShown);
	}
	for (const TPair<int32, TObjectPtr<UGroomComponent>>& G : GroomShown)
	{
		if (G.Value)
		{
			G.Value->SetVisibility(bShown);
		}
	}
	for (const TPair<int32, TObjectPtr<UStaticMeshComponent>>& H : HeadShown)
	{
		if (H.Value)
		{
			H.Value->SetVisibility(bShown);
		}
	}
}

void AColosseumCrowd::SetShown(bool bInShown)
{
	bShown = bInShown;
	ApplyVisibility();
}

void AColosseumCrowd::SetQuality(int32 InQuality)
{
	Quality = FMath::Clamp(InQuality, 1, Shares);
	ApplyVisibility();
}

int32 AColosseumCrowd::NumShown() const
{
	int32 N = 0;
	for (int32 i = 0; i < Groups.Num(); ++i)
	{
		N += Groups[i]->IsVisible() ? Groups[i]->GetInstanceCount() : 0;
	}
	return N;
}

void AColosseumCrowd::SetMood(float Excitement, float WaveAngle, float WaveStrength)
{
	// -ColosseumExcitement=: hold the crowd at one excitement, for stills of it cheering
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumExcitement="), Excitement);
	MoodExcitement = Excitement;
	MoodWaveAngle = WaveAngle;
	MoodWaveStrength = WaveStrength;
	if (!bMoodSet)
	{
		// the first mood is taken as it is: nothing to ease from
		bMoodSet = true;
		ShownQuick = ShownSlow = Excitement;
		ShownWave = WaveStrength;
		MoodHistory.Reset();
		for (FMoodSample& M : MoodAgo)
		{
			M = {0.0f, Excitement, Excitement, WaveAngle, WaveStrength};
		}
	}
}

void AColosseumCrowd::SetFilmClock(float Seconds, int32 Frame)
{
	bFilmClock = true;
	FilmSeconds = Seconds;
	FilmFrame = Frame;
}

void AColosseumCrowd::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// The crowd's clock. In the film it is the film's own (the game mode sets it each frame before the crowd ticks):
	// the engine's time there depends on how many frames the levels took to load, which differs from run to run, and
	// so did the figures' sway (two renders of a frame differed by 8 levels on average in the low pass at 93 s).
	// In the game it is the world's time, as the materials' own Time was.
	float Dt;
	int32 Frame;
	if (bFilmClock)
	{
		if (!bFilmClockSet)
		{
			// from the world's time to the film's: the mood's samples start again (the followers go on)
			bFilmClockSet = true;
			Clock = ClockWas = FilmSeconds;
			MoodHistory.Reset();
		}
		ClockWas = Clock;
		Clock = FilmSeconds;
		Dt = FMath::Clamp(static_cast<float>(Clock - ClockWas), 0.0f, 0.1f);
		Frame = FilmFrame;
	}
	else
	{
		ClockWas = Clock;
		Clock = GetWorld()->GetTimeSeconds();
		Dt = FMath::Min(DeltaSeconds, 0.1f);
		Frame = static_cast<int32>(GFrameCounter % 100000);
	}
	// The crowd follows the arena's mood eased: a blow raises the excitement at once (by 0.12 to 0.55), and shown as
	// it is a large part of the stands stood up within one frame. Two followers, a quick and a slow one; each seat
	// reads its own mix (its lag), so the cheering spreads over a second or two. The wave's strength is eased too.
	// (-ColosseumCrowdInstant: no easing and no time to rise, as it was.)
	static const bool bInstant = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdInstant"));   // as it was: for a before and after
	ShownQuick = bInstant ? MoodExcitement : Follow(ShownQuick, MoodExcitement, Dt, 0.9f);
	ShownSlow = bInstant ? MoodExcitement : Follow(ShownSlow, MoodExcitement, Dt, 2.4f);
	ShownWave = bInstant ? MoodWaveStrength : Follow(ShownWave, MoodWaveStrength, Dt, 0.7f);
	// the mood over the last second, sampled MoodStep apart for the materials (each seat reads it at its own delay)
	const float Now = static_cast<float>(Clock);
	if (MoodHistory.IsEmpty() || Dt > 0.0f)
	{
		MoodHistory.Add({Now, ShownQuick, ShownSlow, MoodWaveAngle, ShownWave});
	}
	else
	{
		MoodHistory.Last() = {Now, ShownQuick, ShownSlow, MoodWaveAngle, ShownWave};
	}
	int32 Old = 0;
	while (Old + 1 < MoodHistory.Num() && MoodHistory[Old + 1].Time <= Now - MoodStep * MoodSamples)
	{
		++Old;
	}
	if (Old > 0)
	{
		MoodHistory.RemoveAt(0, Old, EAllowShrinking::No);
	}
	int32 J = MoodHistory.Num() - 1;
	for (int32 k = 0; k < MoodSamples; ++k)
	{
		const float Then = Now - k * MoodStep;
		while (J > 0 && MoodHistory[J].Time > Then + 1e-4f)
		{
			--J;
		}
		const FMoodSample& A = MoodHistory[J];
		const FMoodSample& B = MoodHistory[FMath::Min(J + 1, MoodHistory.Num() - 1)];
		const float Part = (bInstant || B.Time <= A.Time) ? 0.0f : FMath::Clamp((Then - A.Time) / (B.Time - A.Time), 0.0f, 1.0f);
		const FMoodSample& Src = bInstant ? MoodHistory.Last() : A;
		MoodAgo[k] = bInstant ? Src : FMoodSample{Then, FMath::Lerp(A.Quick, B.Quick, Part), FMath::Lerp(A.Slow, B.Slow, Part),
			A.WaveAngle + FMath::FindDeltaAngleRadians(A.WaveAngle, B.WaveAngle) * Part, FMath::Lerp(A.Wave, B.Wave, Part)};
	}
	const float Seconds = static_cast<float>(FMath::Fmod(Clock, 3600.0));       // as the sway's phases: float time
	const float SecondsWas = static_cast<float>(FMath::Fmod(ClockWas, 3600.0));
	if (Material)
	{
		for (int32 k = 0; k < MoodSamples; ++k)
		{
			static const FName Names[MoodSamples] = {TEXT("Mood0"), TEXT("Mood1"), TEXT("Mood2"), TEXT("Mood3"), TEXT("Mood4"), TEXT("Mood5"),
				TEXT("Mood6"), TEXT("Mood7"), TEXT("Mood8"), TEXT("Mood9"), TEXT("Mood10"), TEXT("Mood11")};
			const FMoodSample& M = MoodAgo[k];
			Material->SetVectorParameterValue(Names[k], FLinearColor(M.Quick, M.Slow, M.WaveAngle, M.Wave));
		}
		Material->SetScalarParameterValue(TEXT("CrowdTime"), Seconds);
		Material->SetScalarParameterValue(TEXT("CrowdFrame"), static_cast<float>(((Frame % 173) + 173) % 173));
		// the old look's cards (build_scene.py: crowd_material) read the mood now only
		Material->SetScalarParameterValue(TEXT("Excitement"), ShownQuick);
		Material->SetScalarParameterValue(TEXT("WaveAngle"), MoodWaveAngle);
		Material->SetScalarParameterValue(TEXT("WaveStrength"), ShownWave);
	}
	for (UMaterialInstanceDynamic* M : NearMaterials)
	{
		M->SetScalarParameterValue(TEXT("CrowdTime"), Seconds);
		M->SetScalarParameterValue(TEXT("CrowdTimeWas"), SecondsWas);
		M->SetScalarParameterValue(TEXT("CrowdFrame"), static_cast<float>(((Frame % 173) + 173) % 173));
	}
	if (bShown && NearKinds.Num() > 0)
	{
		UpdateNear(Dt);
	}
}

void AColosseumCrowd::UpdateNear(float DeltaSeconds)
{
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager)
	{
		return;
	}
	const FVector Camera = PC->PlayerCameraManager->GetCameraLocation();
	// the nearest seats shown at this quality, within reach
	TArray<TPair<float, int32>> Found;
	const FIntPoint Here = CellOf(Camera);
	const int32 Span = FMath::CeilToInt(NearReach / CellSize);
	for (int32 dx = -Span; dx <= Span; ++dx)
	{
		for (int32 dy = -Span; dy <= Span; ++dy)
		{
			if (const TArray<int32>* Cell = SeatCells.Find(Here + FIntPoint(dx, dy)))
			{
				for (int32 i : *Cell)
				{
					const float D = FVector::Dist(Camera, AllSeats[i].Pos);
					if (D < NearReach && AllSeats[i].Share < Quality)
					{
						Found.Emplace(D, i);
					}
				}
			}
		}
	}
	Found.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	// The hand-over follows the farthest seat that gets a mesh: at that distance (Cut) a card is whole and
	// its mesh clear, over the Width before it the card fades out as the mesh fades in. The distance of the
	// n-th nearest seat changes smoothly as the camera moves, so a seat joins or leaves the meshes only
	// where its mesh is invisible (film1 frame 4231: a fixed fade with a capped set made them pop).
	float Cut = NearReach - 50.0f;
	// -ColosseumNearMax=<n>: another cap on the meshes (to measure)
	static const int32 NearMax = []() { int32 V = MaxNear; FParse::Value(FCommandLine::Get(), TEXT("ColosseumNearMax="), V); return FMath::Max(V, 1); }();
	static const bool bLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdLog"));   // the hand-over per frame, to the log
	if (bLog)
	{
		UE_LOG(LogTemp, Display, TEXT("ColosseumCrowd near: %d seats within %.0f cm, cut %.0f cm"), Found.Num(), NearReach,
			Found.Num() > NearMax ? FMath::Min(Cut, Found[NearMax].Key) : Cut);
	}
	if (Found.Num() > NearMax)
	{
		Cut = FMath::Min(Cut, Found[NearMax].Key);
		Found.SetNum(NearMax);
	}
	// for the test modes' readiness (IsNearSettled): the same seats, the camera still
	uint32 SeatsHash = static_cast<uint32>(Found.Num());
	for (const TPair<float, int32>& F : Found)
	{
		SeatsHash = HashCombineFast(SeatsHash, static_cast<uint32>(F.Value));
	}
	NearSteadyFrames = (SeatsHash == NearSeatsHash && FVector::Dist(Camera, NearCamera) < 1.0f) ? NearSteadyFrames + 1 : 0;
	NearSeatsHash = SeatsHash;
	NearCamera = Camera;
	NearFrame = GFrameCounter;
	// The full look's figures nearly match their cards. Each seat changes from card to mesh at once, at its own
	// distance within the band (the materials test the seat's pivot against NearFade + NearWidth x its own share), so
	// the band is a scatter of single seats changing, not a screen of dots; it is 30 to 60 cm, crossed in a third of a
	// second at a walk. The old look's ghosts differed from their cards and needed a long, dithered one.
	const float Width = bFull ? FMath::Clamp(Cut * 0.12f, 30.0f, 60.0f) : FMath::Clamp(Cut * 0.6f, 60.0f, 500.0f);
	if (Material)
	{
		Material->SetScalarParameterValue(TEXT("NearFade"), Cut - Width);
		Material->SetScalarParameterValue(TEXT("NearWidth"), Width);
	}
	for (UMaterialInstanceDynamic* M : NearMaterials)
	{
		M->SetScalarParameterValue(TEXT("NearFade"), Cut - Width);
		M->SetScalarParameterValue(TEXT("NearWidth"), Width);
	}
	if (bFull)
	{
		// how large a figure is in the picture: the film's distances (both films have a focal length of 1.18 frame
		// heights) for this view's, so a closer view or a wider lens keeps the same figures
		float Scale = 1.0f;
		FVector2D Size(0.0, 0.0);
		if (GEngine && GEngine->GameViewport)
		{
			GEngine->GameViewport->GetViewportSize(Size);
		}
		const float Fov = PC->PlayerCameraManager->GetFOVAngle();
		if (Size.X > 0.0 && Size.Y > 0.0 && Fov > 1.0f)
		{
			const float Focal = 0.5f * Size.X / FMath::Tan(FMath::DegreesToRadians(0.5f * Fov)) / FMath::Min(Size.X, Size.Y);
			Scale = FMath::Clamp(1.18f / Focal, 0.25f, 4.0f);
		}
		UpdateKept(Camera, Scale, Cut - Width, DeltaSeconds);
	}
	// A spectator rising to cheer: in the old look the mesh at rest fades into the cheering one as the cards blend.
	// In the full look the mesh at rest rises towards the pose half way up, where the standing one takes over in the
	// same pose and rises on to its own (at cheer 0.5; the two exist together around it). The materials do that from
	// the weight given here (crowd_look.py: RISE_HLSL, SWAP_HLSL).
	const int32 Total = AllSeats.Num();
	TArray<TPair<int32, float>> Shown;
	TArray<float> Cheers;
	for (const TPair<float, int32>& F : Found)
	{
		const FNearSeat& S = AllSeats[F.Value];
		const float* KeptCheer = bFull ? Kept.Find(F.Value) : nullptr;
		float Cheer = KeptCheer ? *KeptCheer : CheerOf(S.Random, S.Azimuth, S.Lag, S.Class);
		// -ColosseumCrowdCheer=<0-1>: every near figure held at that stage of its rise (stills of the rise; the cards
		// are held by their material's HeldCheer, above)
		static const float HeldCheer = []() { float V = -1.0f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdCheer="), V); return V; }();
		if (HeldCheer >= 0.0f)
		{
			Cheer = HeldCheer;
		}
		int32 Rest = S.Kind, Up = CheeringKind(S.Kind);
		if (bFull)
		{
			Cheer = FMath::RoundToFloat(Cheer * 64.0f) / 64.0f;
			Cheers.Add(Cheer);
			Rest = S.Kind * 2;
			Up = S.Kind * 2 + 1;
		}
		// the full look: both meshes around the swap between them (cheer 0.5, crowd_look.py: SWAP_HLSL)
		if (Cheer < (bFull ? 0.62f : 0.99f))
		{
			const float* Ease = GroomEase.Find(F.Value);
			// with the MetaHuman head shown, a veiled figure's rest mesh with the veil draped onto it
			const int32 RestK = (bFull && bMHHeads && Ease && *Ease >= 1.0f && FigureRestKind.IsValidIndex(S.Kind) && FigureRestKind[S.Kind] >= 0)
				? FigureRestKind[S.Kind] : Rest;
			Shown.Emplace(RestK * Total + F.Value, 1.0f - Cheer + (Ease ? *Ease + (bMHHeads ? 2.0f : 0.0f) : 0.0f));
		}
		if (Cheer > (bFull ? 0.38f : 0.01f))
		{
			Shown.Emplace(Up * Total + F.Value, Cheer);
		}
	}
#if !PLATFORM_WASM
	// Colosseum.CrowdFaces (with -ColosseumCrowdFaceTest): a switch drops every groom and head shown, and they ease in again
	const int32 Mode = CVarCrowdFaces.GetValueOnGameThread();
	// Colosseum.CrowdFig <NN> (with -ColosseumCrowdFaceTest): every near seat given figure NN (stills of one figure's
	// head and veil; -1 each seat its own again)
	const int32 Fig = CVarCrowdFig.GetValueOnGameThread();
	bool bRefaces = false;
	static const bool bFaceTestRun = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdFaceTest"));
	if (bFaceTestRun && Fig != ForcedFig && AllSeats.Num() > 0)
	{
		if (KindOwn.Num() != AllSeats.Num())
		{
			KindOwn.SetNum(AllSeats.Num());
			for (int32 i = 0; i < AllSeats.Num(); ++i)
			{
				KindOwn[i] = AllSeats[i].Kind;
			}
		}
		const int32 Want = FigureNumber.IndexOfByKey(Fig);
		for (int32 i = 0; i < AllSeats.Num(); ++i)
		{
			AllSeats[i].Kind = Want != INDEX_NONE ? Want : KindOwn[i];
		}
		ForcedFig = Fig;
		bRefaces = true;
	}
	if ((Mode >= 0 && Mode != FaceMode) || bRefaces)
	{
		if (Mode >= 0)
		{
			FaceMode = Mode;
		}
		for (auto& G : GroomShown)
		{
			if (G.Value)
			{
				G.Value->DestroyComponent();
			}
		}
		for (auto& H : HeadShown)
		{
			if (H.Value)
			{
				H.Value->DestroyComponent();
			}
		}
		GroomShown.Reset();
		HeadShown.Reset();
		GroomEase.Reset();
		if (Mode >= 0)
		{
			bGrooms = Mode >= 1;
			bMHHeads = Mode == 2;
		}
		for (int32 f = 0; f < FigureGrooms.Num(); ++f)
		{
			FigureGrooms[f] = bMHHeads ? FigureGroomsMH[f] : FigureGroomsPlain[f];
		}
	}
#endif
	if (bGrooms && bFull)
	{
		UpdateGrooms(Found, Cheers, DeltaSeconds);
	}
	Shown.Sort([](const TPair<int32, float>& A, const TPair<int32, float>& B) { return A.Key < B.Key; });
	if (Shown == NearShown)
	{
		return;
	}
	// only the components whose figures changed are filled again
	TArray<bool> Changed;
	Changed.Init(false, NearKinds.Num());
	TMap<int32, float> Before;
	for (const TPair<int32, float>& Code : NearShown)
	{
		Before.Add(Code.Key, Code.Value);
	}
	TSet<int32> Now;
	for (const TPair<int32, float>& Code : Shown)
	{
		Now.Add(Code.Key);
		const float* Was = Before.Find(Code.Key);
		if (!Was || *Was != Code.Value)
		{
			Changed[Code.Key / Total] = true;
		}
	}
	for (const TPair<int32, float>& Code : NearShown)
	{
		if (!Now.Contains(Code.Key))
		{
			Changed[Code.Key / Total] = true;
		}
	}
	NearShown = Shown;
	TArray<TArray<FTransform>> Places;
	TArray<TArray<float>> Data;
	Places.SetNum(NearKinds.Num());
	Data.SetNum(NearKinds.Num());
	for (const TPair<int32, float>& Code : Shown)
	{
		const int32 K = Code.Key / Total;
		if (!Changed[K])
		{
			continue;
		}
		const FNearSeat& S = AllSeats[Code.Key % Total];
		Places[K].Emplace(FRotator(0.0f, S.Yaw, 0.0f), S.Pos, FVector(S.Size, S.bMirror ? -S.Size : S.Size, S.Size));
		Data[K].Append({S.Random, static_cast<float>(bFull ? S.Class : S.Kind), Code.Value, S.Size, FMath::DegreesToRadians(S.Yaw), S.Drop});
	}
	for (int32 K = 0; K < NearKinds.Num(); ++K)
	{
		if (!Changed[K])
		{
			continue;
		}
		UInstancedStaticMeshComponent* C = NearKinds[K];
		C->ClearInstances();
		if (Places[K].IsEmpty())
		{
			continue;
		}
		C->AddInstances(Places[K], false, true);
		for (int32 i = 0; i < Places[K].Num(); ++i)
		{
			C->SetCustomData(i, MakeArrayView(&Data[K][i * NearFloats], NearFloats), false);
		}
		C->MarkRenderStateDirty();
	}
}

void AColosseumCrowd::UpdateGrooms(const TArray<TPair<float, int32>>& Found, const TArray<float>& Cheers, float DeltaSeconds)
{
	// the nearest figures at rest that have a groom, within reach
	TSet<int32> Wanted;
	for (int32 i = 0; i < Found.Num() && Wanted.Num() < MaxGroomed; ++i)
	{
		const FNearSeat& S = AllSeats[Found[i].Value];
		if (Found[i].Key < GroomReach && Cheers.IsValidIndex(i) && Cheers[i] <= 0.0f && FigureGrooms.IsValidIndex(S.Kind) && FigureGrooms[S.Kind]
			&& (!bMHHeads || FigureHeads[S.Kind]))
		{
			Wanted.Add(Found[i].Value);
		}
	}
	const float Step = DeltaSeconds / GroomEaseTime;
	for (int32 Seat : Wanted)
	{
		float& E = GroomEase.FindOrAdd(Seat, 0.0f);
		E = FMath::Min(E + Step, 1.0f);
	}
	for (auto It = GroomEase.CreateIterator(); It; ++It)
	{
		if (!Wanted.Contains(It.Key()))
		{
			It.Value() -= Step;
			if (It.Value() <= 0.0f)
			{
				It.RemoveCurrent();
			}
		}
	}
	// a groom shows once its figure is still (ease 1, where the material drops the texture's beard and brows)
	for (auto It = GroomShown.CreateIterator(); It; ++It)
	{
		const float* E = GroomEase.Find(It.Key());
		if (!Wanted.Contains(It.Key()) || !E || *E < 1.0f)
		{
			if (It.Value())
			{
				It.Value()->DestroyComponent();
			}
			TObjectPtr<UStaticMeshComponent> HeadComp;
			if (HeadShown.RemoveAndCopyValue(It.Key(), HeadComp) && HeadComp)
			{
				HeadComp->DestroyComponent();
			}
			It.RemoveCurrent();
		}
	}
	for (int32 Seat : Wanted)
	{
		if (GroomEase.FindRef(Seat) < 1.0f || GroomShown.Contains(Seat))
		{
			continue;
		}
		const FNearSeat& S = AllSeats[Seat];
		UGroomComponent* G = NewObject<UGroomComponent>(this);
		G->SetupAttachment(GetRootComponent());
		G->SetMobility(EComponentMobility::Movable);
		G->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		G->SetWorldTransform(FTransform(FRotator(0.0f, S.Yaw, 0.0f), S.Pos, FVector(S.Size, S.bMirror ? -S.Size : S.Size, S.Size)));
		G->SetGroomAsset(FigureGrooms[S.Kind]);
		GroomColour(G, S.Random);
		G->SetVisibility(bShown);
		G->RegisterComponent();
		GroomShown.Add(Seat, G);
		if (bMHHeads && FigureHeads[S.Kind])
		{
			UStaticMeshComponent* H = NewObject<UStaticMeshComponent>(this);
			H->SetupAttachment(GetRootComponent());
			H->SetMobility(EComponentMobility::Movable);
			H->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			H->SetStaticMesh(FigureHeads[S.Kind]);
			H->SetWorldTransform(G->GetComponentTransform());
			H->SetVisibility(bShown);
			H->RegisterComponent();
			HeadShown.Add(Seat, H);
		}
	}
}

// The groom's colour is the seat's own hair tone (crowd_look.py near_material: hairTone, by h5 = frac(Rnd * 71.9 +
// 0.31); the same bands as MetaHuman melanin and redness), so beard, brows and the MetaHuman hair match the hair the
// figure shows from further off; grey as the seat's grey tones, otherwise a little by the figure's age (the groom
// material's own WhiteAmount: ue/scripts/crowd_grooms.py hair_colour)
void AColosseumCrowd::GroomColour(UGroomComponent* G, float Random)
{
	const float H5 = FMath::Frac(Random * 71.9f + 0.31f);
	float Melanin = 0.98f, Redness = 0.15f, Grey = 0.0f;
	if (H5 < 0.26f) { Melanin = 0.98f; Redness = 0.15f; }                  // black
	else if (H5 < 0.56f) { Melanin = 0.93f; Redness = 0.30f; }             // dark brown
	else if (H5 < 0.76f) { Melanin = 0.76f; Redness = 0.35f; }             // brown
	else if (H5 < 0.85f) { Melanin = 0.55f; Redness = 0.40f; }             // light brown
	// (grey: the strands' own melanin light too, or the share of grey strands read as a near-black beard under a grey
	// head of hair, the podium's 1 m zoom, 2026-12-22)
	else if (H5 < 0.93f) { Melanin = 0.45f; Redness = 0.10f; Grey = 0.75f; }   // grey
	else if (H5 < 0.96f) { Melanin = 0.25f; Redness = 0.05f; Grey = 0.95f; }   // light grey
	else { Melanin = 0.70f; Redness = 0.85f; }                             // auburn
	UMaterialInstanceDynamic* M = G->CreateDynamicMaterialInstance(0);
	if (!M)
	{
		return;
	}
	// (MetaHuman's unified hair material, ue/scripts/emperor.py hair_instance)
	float Age = 0.0f;
	M->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Gray Hair Amount")), Age);
	M->SetScalarParameterValue(TEXT("Melanin"), Melanin);
	M->SetScalarParameterValue(TEXT("Redness"), Redness);
	M->SetScalarParameterValue(TEXT("Gray Hair Amount"), FMath::Max(Grey, Age * 0.35f));
}

void AColosseumCrowd::UpdateKept(const FVector& Camera, float Scale, float MeshFade, float DeltaSeconds)
{
	// Close spectators (the user, 2026-12-19: "close up ones need either to stay seated while camera pans, or
	// transition should take at least 2 seconds to look realistic"). A card rises in five pictures (POSE_HLSL); slowed
	// down its steps would show. So, by the film's distances (Scale: see UpdateNear):
	//   - within HoldIn a seat is kept: it starts from whatever it shows when it comes that close;
	//   - kept, a near mesh (clear of the hand-over band) rises or sits towards its own rule over 2-3 s (NearRise x
	//     0.8-1.2), eased in and out, and a card holds its pose;
	//   - past HoldOut (3 m further, so the edge does not flicker) a kept card goes on to its own rule in 0.6-1.2 s
	//     and is then let go: the material follows its rule again (CHEER_HLSL), which it then matches.
	// The cards and meshes read the same value, so a kept pose goes on across the hand-over. In the film all this
	// runs on the film's clock and camera, one step a frame, so a render gives the same frames whatever it saves.
	// -ColosseumCrowdHold=<m> (0: off, as before), -ColosseumCrowdNearRise=<s>.
	static const float HoldIn = []() { float V = 20.0f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdHold="), V); return FMath::Max(V, 0.0f) * 100.0f; }();
	static const float NearRise = []() { float V = 2.5f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdNearRise="), V); return FMath::Max(V, 0.1f); }();
	static const bool bLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdLog"));
	const float HoldOut = HoldIn + 300.0f;
	if (HoldIn > 0.0f)
	{
		// the seats coming close
		const float Reach = FMath::Max(HoldIn / Scale, NearReach);
		const FIntPoint Here = CellOf(Camera);
		const int32 Span = FMath::CeilToInt(Reach / CellSize);
		for (int32 dx = -Span; dx <= Span; ++dx)
		{
			for (int32 dy = -Span; dy <= Span; ++dy)
			{
				if (const TArray<int32>* Cell = SeatCells.Find(Here + FIntPoint(dx, dy)))
				{
					for (int32 i : *Cell)
					{
						const FNearSeat& S = AllSeats[i];
						if (S.Share >= Quality || Kept.Contains(i))
						{
							continue;
						}
						const float D = FVector::Dist(Camera, S.Pos);
						if (D * Scale < HoldIn || D < NearReach)
						{
							Kept.Add(i, CheerOf(S.Random, S.Azimuth, S.Lag, S.Class));
						}
					}
				}
			}
		}
	}
	// ease: the speed over the rise, slow at either end (normalised: the whole rise takes the seat's time)
	auto Eased = [](float V) { return 1.4461f * (0.3f + 2.8f * V * (1.0f - V)); };
	int32 Moving = 0, Holding = 0, Leaving = 0;
	for (auto It = Kept.CreateIterator(); It; ++It)
	{
		const FNearSeat& S = AllSeats[It.Key()];
		float& V = It.Value();
		const float D = FVector::Dist(Camera, S.Pos);
		if (HoldIn > 0.0f && D < MeshFade - 30.0f)
		{
			const float Goal = CheerOf(S.Random, S.Azimuth, S.Lag, S.Class);
			const float Time = NearRise * (0.8f + 0.4f * FMath::Frac(S.Random * 47.9f + 0.29f));
			const float Step = DeltaSeconds / Time * Eased(V);
			V = Goal > V ? FMath::Min(V + Step, Goal) : FMath::Max(V - Step, Goal);
			Moving += V != Goal;
		}
		else if (HoldIn > 0.0f && D * Scale < HoldOut)
		{
			++Holding;
		}
		else
		{
			const float Goal = CheerOf(S.Random, S.Azimuth, S.Lag, S.Class);
			const float Step = DeltaSeconds / (2.0f * (0.30f + 0.30f * FMath::Frac(S.Random * 59.1f + 0.71f)));
			V = Goal > V ? FMath::Min(V + Step, Goal) : FMath::Max(V - Step, Goal);
			++Leaving;
			if (FMath::Abs(V - Goal) < 0.002f)
			{
				It.RemoveCurrent();
			}
		}
	}
	// to the cards: only the groups with a seat changed are sent again
	TSet<int32> Dirty;
	auto Send = [&](int32 Seat, float Code)
	{
		const FNearSeat& S = AllSeats[Seat];
		if (Groups.IsValidIndex(S.Group))
		{
			Groups[S.Group]->SetCustomDataValue(S.Instance, KeptFloat, Code, false);
			Dirty.Add(S.Group);
		}
	};
	for (const TPair<int32, float>& K : Kept)
	{
		const float Code = 1.0f + FMath::RoundToFloat(K.Value * 256.0f) / 256.0f;
		float& Sent = KeptSent.FindOrAdd(K.Key, 0.0f);
		if (Sent != Code)
		{
			Sent = Code;
			Send(K.Key, Code);
		}
	}
	for (auto It = KeptSent.CreateIterator(); It; ++It)
	{
		if (!Kept.Contains(It.Key()))
		{
			Send(It.Key(), 0.0f);
			It.RemoveCurrent();
		}
	}
	for (int32 g : Dirty)
	{
		Groups[g]->MarkRenderStateDirty();
	}
	if (bLog)
	{
		UE_LOG(LogTemp, Display, TEXT("ColosseumCrowd kept: %d (moving %d, holding %d, leaving %d), scale %.2f, %d groups sent"),
			Kept.Num(), Moving, Holding, Leaving, Scale, Dirty.Num());
	}
}

bool AColosseumCrowd::IsNearSettled(FString* Why) const
{
	// near figures are placed in UpdateNear (each frame while the crowd is shown); not shown, or not updated in the
	// last frames (hidden): nothing to wait for
	constexpr int32 SteadyFrames = 10;
	if (!bShown || NearKinds.Num() == 0 || GFrameCounter > NearFrame + 2)
	{
		return true;
	}
	if (NearSteadyFrames >= SteadyFrames)
	{
		return true;
	}
	if (Why)
	{
		*Why = FString::Printf(TEXT("near crowd steady %d of %d frames"), NearSteadyFrames, SteadyFrames);
	}
	return false;
}
