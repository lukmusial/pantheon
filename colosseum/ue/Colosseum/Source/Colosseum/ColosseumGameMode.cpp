#include "ColosseumGameMode.h"

#include "ColosseumArena.h"
#include "ColosseumArrival.h"
#include "ColosseumCrowd.h"
#include "ColosseumFigure.h"
#include "ColosseumSound.h"
#include "ColosseumTime.h"
#include "ColosseumVisitor.h"
#include "ColosseumWalkTests.h"
#include "MonumentsHUD.h"
#include "MonumentsInvaders.h"
#include "Components/CapsuleComponent.h"
#include "Components/InputComponent.h"
#include "EngineUtils.h"
#include "Engine/Engine.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/DefaultPawn.h"
#include "GameFramework/GameUserSettings.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/MeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/UObjectIterator.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RHI.h"
#include "RHIStats.h"
#include "RenderTimer.h"
#include "UnrealClient.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "ContentStreaming.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#include "TextureCompiler.h"
#endif

namespace
{
	FVector ToUnreal(const FVector& B) { return FVector(B.X, -B.Y, B.Z) * 100.0; }

	constexpr float WarmSeconds = 4.0f;
	constexpr float MeasureSeconds = 4.0f;

	void SetCVar(const TCHAR* Name, float Value)
	{
		if (IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			C->Set(Value, ECVF_SetByCode);
		}
	}
}

AColosseumGameMode::AColosseumGameMode()
{
	PrimaryActorTick.bCanEverTick = true;
	DefaultPawnClass = ADefaultPawn::StaticClass();
}


#if !UE_BUILD_SHIPPING
// Colosseum.CloudTest <cloud shadow strength> <clouds in the sky light's capture 0|1>: what the Pantheon's clouds
// (shared/ue/scripts/volumetric_clouds.py: 0.6 and 1) cost, measured in one run (bench view files' "exec" lines)
static FAutoConsoleCommandWithWorldAndArgs GColosseumCloudTest(TEXT("Colosseum.CloudTest"),
	TEXT("Colosseum.CloudTest <cloud shadow strength> <clouds in the sky light capture 0|1>"),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		const float Strength = Args.Num() > 0 ? FCString::Atof(*Args[0]) : 0.6f;
		const bool bCapture = Args.Num() > 1 ? FCString::Atoi(*Args[1]) != 0 : true;
		int32 Suns = 0, Clouds = 0;
		for (TObjectIterator<UDirectionalLightComponent> It; It; ++It)
		{
			if (It->GetWorld() == World && It->IsUsedAsAtmosphereSunLight())
			{
				It->bCastCloudShadows = Strength > 0.0f;   // 0: as the shadows-off sample (volumetric_clouds.set_sun), no cloud shadow map
				It->CloudShadowStrength = Strength;
				It->MarkRenderStateDirty();
				++Suns;
			}
		}
		for (TObjectIterator<UVolumetricCloudComponent> It; It; ++It)
		{
			if (It->GetWorld() == World)
			{
				It->SetVisibleInRealTimeSkyCaptures(bCapture);
				++Clouds;
			}
		}
		UE_LOG(LogTemp, Display, TEXT("Colosseum.CloudTest: cloud shadow strength %.2f on %d sun(s), clouds in the capture %d on %d"),
			Strength, Suns, bCapture ? 1 : 0, Clouds);
	}));
#endif

void AColosseumGameMode::InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage)
{
	Super::InitGame(MapName, Options, ErrorMessage);
	FString Unused;
	bWalk = !FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilm="), Unused) && !FParse::Value(FCommandLine::Get(), TEXT("ColosseumBench="), Unused);
	if (bWalk)
	{
		DefaultPawnClass = AColosseumVisitor::StaticClass();
		HUDClass = AMonumentsHUD::StaticClass();
	}
}

void AColosseumGameMode::RestartPlayer(AController* NewPlayer)
{
	if (bWalk)
	{
		// in the west gate passage (AColosseumArrival), or for the fixtures on the sand as before
		RestartPlayerAtTransform(NewPlayer, AColosseumArrival::Wanted() ? AColosseumArrival::StartTransform() : AColosseumVisitor::StartTransform());
		return;
	}
	const FVector Eye = ToUnreal(FVector(-20.0, -4.0, 1.7));
	RestartPlayerAtTransform(NewPlayer, FTransform((ToUnreal(FVector(30.0, 12.0, 14.0)) - Eye).Rotation(), Eye));
}

void AColosseumGameMode::StartWalk()
{
	// the hidden mosaics (reference/invaders.json, copied to Content/Data by ue/build.sh invaders)
	Invaders = GetWorld()->SpawnActor<AMonumentsInvaders>();
	Invaders->SlotName = TEXT("ColosseumInvaders");
	Invaders->Load(FPaths::ProjectContentDir() / TEXT("Data/invaders.json"));
	Invaders->SetWorldState(Time->IsPast() ? AColosseumVisitor::Past : AColosseumVisitor::Ruin);
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	AColosseumVisitor* Visitor = PC ? Cast<AColosseumVisitor>(PC->GetPawn()) : nullptr;
	if (Visitor)
	{
		Visitor->SetWorldState(Time->IsPast() ? AColosseumVisitor::Past : AColosseumVisitor::Ruin);
	}
	TWeakObjectPtr<AColosseumVisitor> WeakVisitor(Visitor);
	TWeakObjectPtr<AMonumentsInvaders> WeakInvaders(Invaders);
	Time->OnStateChanged.AddLambda([WeakVisitor, WeakInvaders](bool bPast)
	{
		const FName State = bPast ? AColosseumVisitor::Past : AColosseumVisitor::Ruin;
		if (WeakVisitor.IsValid())
		{
			WeakVisitor->SetWorldState(State);
		}
		if (WeakInvaders.IsValid())
		{
			WeakInvaders->SetWorldState(State);
		}
	});
	// behind the frozen picture of a switch: out of the walls or off the void, onto free floor (or flying)
	Time->OnSwapped.AddLambda([WeakVisitor]()
	{
		if (WeakVisitor.IsValid())
		{
			WeakVisitor->StandOnFreeFloor();
		}
	});
	if (PC && PC->MyHUD)
	{
		if (AMonumentsHUD* Hud = Cast<AMonumentsHUD>(PC->MyHUD))
		{
			TWeakObjectPtr<AColosseumTime> WeakTime(Time);
			// (web: a switch asked for while the other state still loads waits for it, AColosseumTime)
			Hud->StatusExtra = [WeakTime]()
			{
				const bool bToday = WeakTime.IsValid() && !WeakTime->IsPast();
				FString S = bToday ? FString(TEXT("today")) : FString(TEXT("c. 130 AD"));
				if (WeakTime.IsValid() && WeakTime->IsSwitchWaiting())
				{
					S += bToday ? TEXT(" (loading c. 130 AD...)") : TEXT(" (loading today...)");
				}
				return S;
			};
		}
	}
	if (AColosseumArrival::Wanted())
	{
		AColosseumArrival* Arrival = GetWorld()->SpawnActor<AColosseumArrival>();
		Arrival->Time = Time;
		Arrival->Sound = Sound;
	}
	FString TestDir;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumWalkTest="), TestDir))
	{
		AColosseumWalkTests* Tests = GetWorld()->SpawnActor<AColosseumWalkTests>();
		Tests->Dir = TestDir;
		Tests->Time = Time;
	}
}

void AColosseumGameMode::BeginPlay()
{
	Super::BeginPlay();
	Time = GetWorld()->SpawnActor<AColosseumTime>();
	// the sound in the world (silent under -nosound); the film records it (TickFilm)
	Sound = GetWorld()->SpawnActor<AColosseumSound>();
	Sound->SetTime(Time);
	// the Pantheon app's "smooth": high, 50 % internal resolution
	if (UGameUserSettings* Settings = UGameUserSettings::GetGameUserSettings())
	{
		Settings->SetOverallScalabilityLevel(2);
		Settings->ApplyNonResolutionSettings();
	}
	SetCVar(TEXT("r.ScreenPercentage"), 50.0f);
	SetCVar(TEXT("r.Lumen.ScreenProbeGather.DownsampleFactor"), 12.0f);
	// -ColosseumPercent=<n>: another internal resolution (the browser version's tests)
	float StartPercent = 0.0f;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumPercent="), StartPercent) && StartPercent > 0.0f)
	{
		SetCVar(TEXT("r.ScreenPercentage"), StartPercent);
	}

	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		PC->InputComponent->BindKey(EKeys::T, IE_Pressed, Time.Get(), &AColosseumTime::Switch);
		PC->InputComponent->BindKey(EKeys::G, IE_Pressed, Time.Get(), &AColosseumTime::ToggleGhosts);
		// 1, 2, 3: half, three quarters or all of the crowd
		const FKey QualityKeys[] = {EKeys::One, EKeys::Two, EKeys::Three};
		for (int32 q = 0; q < 3; ++q)
		{
			PC->InputComponent->BindKey(QualityKeys[q], IE_Pressed, this, q == 0 ? &AColosseumGameMode::QualityLow : q == 1 ? &AColosseumGameMode::QualityMid : &AColosseumGameMode::QualityHigh);
		}
	}
#if !UE_BUILD_SHIPPING
	{
		// look samples of the browser fountain's glass (rimvid35): -ColosseumGlass=<opacity face>,<sheen face>
		FString Glass;
		TArray<FString> P;
		if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumGlass="), Glass, false) && Glass.ParseIntoArray(P, TEXT(",")) == 2)
		{
			GlassFace = FVector2f(FCString::Atof(*P[0]), FCString::Atof(*P[1]));
		}
	}
#endif
	FString FilmFile;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilm="), FilmFile) && LoadFilm(FilmFile))
	{
#if !UE_BUILD_SHIPPING
		// -ColosseumFilmRealTime: the path flown live on the game's clock, as a player would see it (a browser page
		// recorded as video): no saved frames, no sound recording, and the game's own resolution and frame pacing
		bFilmRealTime = FParse::Param(FCommandLine::Get(), TEXT("ColosseumFilmRealTime"));
#endif
		float Percent = 100.0f;   // the film is drawn at full resolution
		if (!bFilmRealTime)
		{
			SetCVar(TEXT("r.VSync"), 0.0f);
			SetCVar(TEXT("t.MaxFPS"), 0.0f);
			// occlusion is tested against the frame before, so whatever a fast camera uncovers (the cavea through
			// the gate, a wedge of the crowd past a pier) would be missing for a frame; the film is not drawn live
			SetCVar(TEXT("r.AllowOcclusionQueries"), 0.0f);
		}
		if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilmPercent="), Percent) || !bFilmRealTime)
		{
			SetCVar(TEXT("r.ScreenPercentage"), Percent);
		}
		Time->SetPast(true);
		Time->SetGhosts(true);
		int32 Quality = 3;   // -ColosseumFilmQuality=<1-3>: the crowd's
		FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilmQuality="), Quality);
		SetQuality(FMath::Clamp(Quality, 1, 3));
		return;
	}
	if (!FParse::Value(FCommandLine::Get(), TEXT("ColosseumBench="), BenchDir))
	{
		Time->SetPast(true);
		Time->SetGhosts(true);
		// the walk-through: the games run on their own, a greeting before the emperor, then the fights, in a loop;
		// from the gate passage they wait for the visitor to come onto the sand (AColosseumArrival)
		if (AColosseumArena* Arena = Time->GetArena())
		{
			Arena->StartProgramme(bWalk && AColosseumArrival::Wanted());
		}
		if (bWalk)
		{
			StartWalk();
			bTrace = FParse::Param(FCommandLine::Get(), TEXT("ColosseumTrace"));
		}
		return;
	}
	SetCVar(TEXT("r.VSync"), 0.0f);
	SetCVar(TEXT("t.MaxFPS"), 0.0f);
	bProfile = FParse::Param(FCommandLine::Get(), TEXT("ColosseumBenchProfile"));
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumBenchEarly="), EarlyShot);
	FString ViewFile;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumViews="), ViewFile))
	{
		// one view a line: name past|ruin ghosts(0/1) eye x y z, target x y z (Blender metres), field of view[, quality 1-3];
		// "exec <console command>" runs that command as the next view is taken up (e.g. Colosseum.CloudTest, above)
		TArray<FString> Lines;
		FFileHelper::LoadFileToStringArray(Lines, *ViewFile);
		FString Exec;
		for (const FString& Line : Lines)
		{
			if (Line.StartsWith(TEXT("exec ")))
			{
				// several exec lines before one view all run, in order (crowd38: screen percentage and crowd faces)
				Exec = Exec.IsEmpty() ? Line.Mid(5).TrimStartAndEnd() : Exec + TEXT("\n") + Line.Mid(5).TrimStartAndEnd();
				continue;
			}
			TArray<FString> W;
			const int32 N = Line.ParseIntoArrayWS(W);
			if ((N == 10 || N == 11) && !Line.StartsWith(TEXT("#")))
			{
				FStep Step{W[0], FVector(FCString::Atod(*W[3]), FCString::Atod(*W[4]), FCString::Atod(*W[5])),
					FVector(FCString::Atod(*W[6]), FCString::Atod(*W[7]), FCString::Atod(*W[8])), W[1] == TEXT("past"), W[2] == TEXT("1")};
				Step.Fov = FCString::Atof(*W[9]);
				Step.Quality = N == 11 ? FCString::Atoi(*W[10]) : 3;   // optional: the crowd's quality, 1-3
				Step.Exec = MoveTemp(Exec);
				Exec.Reset();
				Steps.Add(Step);
			}
		}
		Report = TEXT("view,state,ghosts,quality,fps,frame_ms,gpu_ms,game_ms,render_ms\n");
		return;
	}
	const TTuple<const TCHAR*, FVector, FVector> Views[] = {
		{TEXT("arena"), FVector(-30, -6, 1.7), FVector(30, 12, 14)},
		{TEXT("frontrow"), FVector(0, -28, 5.6), FVector(4, 30, 12)},
		{TEXT("top"), FVector(-6, -52, 24), FVector(4, 30, 6)},
		{TEXT("air"), FVector(60, -110, 110), FVector(0, 0, 8)},
		{TEXT("outside"), FVector(40, 150, 1.7), FVector(0, 60, 20)}};
	for (const auto& V : Views)
	{
		Steps.Add({V.Get<0>(), V.Get<1>(), V.Get<2>(), true, false});
		Steps.Add({V.Get<0>(), V.Get<1>(), V.Get<2>(), true, true});
		Steps.Add({V.Get<0>(), V.Get<1>(), V.Get<2>(), false, false});
	}
	// both directions, every frame saved; tools/check_switch.py looks for a flash of the new state
	for (int32 i = 0; i < 4; ++i)
	{
		const auto& V = Views[i / 2 * 2];
		const bool bFromPast = i % 2 == 0;
		Steps.Add({FString::Printf(TEXT("switch_%s_from_%s"), V.Get<0>(), bFromPast ? TEXT("past") : TEXT("ruin")), V.Get<1>(), V.Get<2>(), bFromPast, true, true});
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("ColosseumSwitchOnly")))   // with -UseFixedTimeStep -FPS=60
	{
		bSaveSwitch = true;
		Steps.RemoveAll([](const FStep& S) { return !S.bSwitch; });
	}
	Report = TEXT("view,state,ghosts,quality,fps,frame_ms,gpu_ms,game_ms,render_ms\n");
}

void AColosseumGameMode::SetQuality(int32 Quality) const
{
	if (Time && Time->GetCrowd())
	{
		Time->GetCrowd()->SetQuality(Quality);
	}
}

void AColosseumGameMode::Place(const FStep& Step) const
{
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		const FVector Eye = ToUnreal(Step.Eye);
		if (APawn* Pawn = PC->GetPawn())
		{
			Pawn->SetActorEnableCollision(false);
			Pawn->SetActorLocation(Eye);
		}
		PC->PlayerCameraManager->SetFOV(Step.Fov);
		FRotator View = (ToUnreal(Step.LookAt) - Eye).Rotation();
		View.Roll = Step.Roll;
		PC->SetControlRotation(View);
	}
}

void AColosseumGameMode::Shoot(const FString& Name) const
{
#if PLATFORM_WASM
	// the browser version: the web harness (run_page.py) takes the page's picture when it reads this line
	UE_LOG(LogTemp, Display, TEXT("HARNESS SHOT %s"), *Name);
#else
	FScreenshotRequest::RequestScreenshot(BenchDir / Name + TEXT(".png"), false, false);
#endif
}

void AColosseumGameMode::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	TickGlassSample(DeltaSeconds);
	if (bTrace)
	{
		TickTrace(DeltaSeconds);
	}
	if (!BenchDir.IsEmpty())
	{
		TickBench(DeltaSeconds);
	}
	else if (Film.Num() > 0)
	{
		TickFilm(DeltaSeconds);
	}
}

void AColosseumGameMode::TickGlassSample(float DeltaSeconds)
{
#if !UE_BUILD_SHIPPING
	// -ColosseumGlass: every mesh drawn with the web fountain's glass instance gets one dynamic instance of it with the
	// two face-on parameters set (web_fountain.py material(): OpacityFace, SheenFace). Checked once a second, as the
	// state levels stream in after the start; the shipped instance is unchanged.
	if (GlassFace.X < 0.0f || (GlassCheck -= DeltaSeconds) > 0.0f)
	{
		return;
	}
	GlassCheck = 1.0f;
	int32 Swapped = 0;
	for (TObjectIterator<UMeshComponent> It; It; ++It)
	{
		UMeshComponent* Mesh = *It;
		if (!IsValid(Mesh) || Mesh->GetWorld() != GetWorld() || !Mesh->IsRegistered())
		{
			continue;
		}
		for (int32 i = 0; i < Mesh->GetNumMaterials(); ++i)
		{
			UMaterialInterface* M = Mesh->GetMaterial(i);
			if (!M || M == GlassSample || M->GetFName() != FName(TEXT("MI_WebFallsLiquid")))
			{
				continue;
			}
			if (!GlassSample)
			{
				GlassSample = UMaterialInstanceDynamic::Create(M, this);
				GlassSample->SetScalarParameterValue(TEXT("OpacityFace"), GlassFace.X);
				GlassSample->SetScalarParameterValue(TEXT("SheenFace"), GlassFace.Y);
			}
			Mesh->SetMaterial(i, GlassSample);
			++Swapped;
		}
	}
	if (Swapped > 0)
	{
		UE_LOG(LogTemp, Display, TEXT("Colosseum look sample: glass OpacityFace %.3f SheenFace %.3f on %d more slots"), GlassFace.X, GlassFace.Y, Swapped);
	}
#endif
}

void AColosseumGameMode::TickTrace(float DeltaSeconds)
{
	TraceTime += DeltaSeconds;
	if (TraceTime < 1.0f)
	{
		return;
	}
	TraceTime = 0.0f;
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	const AColosseumVisitor* Visitor = PC ? Cast<AColosseumVisitor>(PC->GetPawn()) : nullptr;
	if (!Visitor)
	{
		return;
	}
	// feet in Blender metres (the capsule's bottom), the movement mode, the state and the invaders found
	const FVector Feet = Visitor->GetActorLocation() - FVector(0.0, 0.0, Visitor->GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
	const UCharacterMovementComponent* Move = Visitor->GetCharacterMovement();
	const TCHAR* Mode = Visitor->IsFlying() ? TEXT("flying") : Move->IsMovingOnGround() ? TEXT("walking") : Move->IsFalling() ? TEXT("falling") : TEXT("other");
	UE_LOG(LogTemp, Display, TEXT("UE_RUN VISITOR x=%.2f y=%.2f z=%.2f mode=%s speed=%.2f state=%s found=%d"), Feet.X / 100.0, -Feet.Y / 100.0, Feet.Z / 100.0,
		Mode, Visitor->GetVelocity().Size() / 100.0, Time && Time->IsPast() ? TEXT("past") : TEXT("ruin"), Invaders ? Invaders->NumFound() : -1);
}

bool AColosseumGameMode::LoadFilm(const FString& File)
{
	// The film is recorded from the game itself, offscreen, with a fixed time step (-UseFixedTimeStep -FPS=30),
	// so game time advances by exactly one film frame per rendered frame however long a frame takes, and the
	// bout, which is seeded, is the same on every run. One line each (# comments):
	//     <seconds> <x y z> <look-at x y z> <field of view>     a camera key, Blender metres
	//     salute <seconds>     the pair go to stand before the emperor's box (give 0: from the start)
	//     raise <seconds>      and raise their swords to him
	//     bout <seconds>       the bout begins
	//     ruin <seconds>       the switch to today (keep the camera still for about 1.5 s from here)
	//     ghosts <seconds> 0|1
	//     hit <seconds> [bout] an exchange of that bout (0-3, default 0: the lead pair before the box) starts
	//                          and its first blow lands
	//     follow <from> <to> look|both <x y> [bout]   the keys are written for that bout's fight standing at
	//                          x y; between those times what the camera looks at (and with both, the camera
	//                          too) moves by how far the fight is from there, easing in and out over 2 s
	// The camera flies a smooth curve through the keys (Hermite, Catmull-Rom tangents in time); a key that
	// repeats its neighbour's place is a hold. Options:
	//     -ColosseumFilmOut=<folder>   where the frames and cues.csv go (default Saved/Film)
	//     -ColosseumFilmStep=<n>       save only every n-th frame (a quick look at the path)
	//     -ColosseumFilmFrom=<s> -ColosseumFilmTo=<s>   save only that part (the frames before still run, so
	//                                  the bout is where it would be)
	//     -ColosseumFilmWarm=<s>       seconds held on the first key first, for the lighting (default 6)
	//     -ColosseumFilmPercent=<n>    internal resolution (default 100)
	// With sound (ue/film.sh passes -DeterministicAudio) the main mix of the saved span is written to
	// <folder>/mix_ue.wav, sample-locked to the frames (AColosseumSound; its options there).
	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *File))
	{
		UE_LOG(LogTemp, Error, TEXT("ColosseumFilm: cannot read %s"), *File);
		return false;
	}
	for (const FString& Raw : Lines)
	{
		const FString Line = Raw.TrimStartAndEnd();
		if (Line.IsEmpty() || Line.StartsWith(TEXT("#")))
		{
			continue;
		}
		TArray<FString> F;
		Line.ParseIntoArrayWS(F);
		if (F[0] == TEXT("follow") && F.Num() >= 6)
		{
			FFilmFollow W;
			W.T0 = FCString::Atof(*F[1]);
			W.T1 = FCString::Atof(*F[2]);
			W.bEye = F[3] == TEXT("both");
			W.From = FVector(FCString::Atod(*F[4]), FCString::Atod(*F[5]), 0.0);
			W.Bout = F.Num() >= 7 ? FCString::Atoi(*F[6]) : 0;
			FilmFollows.Add(W);
			continue;
		}
		if (!F[0].IsNumeric())
		{
			if (F.Num() >= 2)
			{
				FilmEvents.Emplace(FCString::Atof(*F[1]), F.Num() > 2 ? F[0] + TEXT(" ") + F[2] : F[0]);
			}
			continue;
		}
		if (F.Num() < 8)
		{
			continue;
		}
		FFilmKey K;
		K.Time = FCString::Atof(*F[0]);
		K.Eye = FVector(FCString::Atod(*F[1]), FCString::Atod(*F[2]), FCString::Atod(*F[3]));
		K.LookAt = FVector(FCString::Atod(*F[4]), FCString::Atod(*F[5]), FCString::Atod(*F[6]));
		K.Fov = FCString::Atof(*F[7]);
		K.Roll = F.Num() > 8 ? FCString::Atof(*F[8]) : 0.0f;
		Film.Add(K);
	}
	if (Film.Num() < 2)
	{
		UE_LOG(LogTemp, Error, TEXT("ColosseumFilm: %s has fewer than two keys"), *File);
		Film.Empty();
		return false;
	}
	Film.StableSort([](const FFilmKey& A, const FFilmKey& B) { return A.Time < B.Time; });
	FilmEvents.StableSort([](const TPair<float, FString>& A, const TPair<float, FString>& B) { return A.Key < B.Key; });
	FilmDir = FPaths::ProjectSavedDir() / TEXT("Film");
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilmOut="), FilmDir);
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilmStep="), FilmStep);
	FilmStep = FMath::Max(FilmStep, 1);
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilmFrom="), FilmStart);
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilmTo="), FilmEnd);
	float Warm = 6.0f;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilmWarm="), Warm);
	FilmWarmFrames = FMath::RoundToInt(Warm * FilmFps);
	Cues = TEXT("frame,time,past,excitement,wave,clashes,hits,x,y,z,yaw,fight_x,fight_y,b1_x,b1_y,b2_x,b2_y,b3_x,b3_y,event\n");
	UE_LOG(LogTemp, Display, TEXT("ColosseumFilm: %d keys, %d events, %.1f s, to %s"), Film.Num(), FilmEvents.Num(), Film.Last().Time, *FilmDir);
	return true;
}

void AColosseumGameMode::FilmEvent(const FString& What)
{
	AColosseumArena* Arena = Time->GetArena();
	if (What == TEXT("salute") && Arena)
	{
		Arena->HoldSalute();
	}
	else if (What == TEXT("raise") && Arena)
	{
		Arena->SetSaluteRaised(true);
		AColosseumFigure::SaluteAll(GetWorld());    // and Hadrian answers
	}
	else if (What == TEXT("bout") && Arena)
	{
		Arena->StartBout();
	}
	else if (What.StartsWith(TEXT("hit")) && Arena)
	{
		// "hit" or "hit <bout>"
		FString Bout;
		Arena->ForceHit(What.Split(TEXT(" "), nullptr, &Bout) ? FCString::Atoi(*Bout) : 0);
	}
	else if (What == TEXT("ruin"))
	{
		Time->Switch();
	}
	else if (What.StartsWith(TEXT("ghosts ")))
	{
		Time->SetGhosts(What.EndsWith(TEXT("1")));
	}
	UE_LOG(LogTemp, Display, TEXT("ColosseumFilm: %s"), *What);
}

void AColosseumGameMode::TickFilm(float DeltaSeconds)
{
	if (FilmTick < 0 && !Time->IsReady())
	{
		return;   // the levels are still loading
	}
	++FilmTick;
	if (bFilmRealTime)
	{
		// the clock runs from the first ready frame; the frame number follows it (the warm-up, the cue sheet)
		const float Before = FilmClock;
		FilmClock = FilmClock < 0.0f ? 0.0f : FilmClock + DeltaSeconds;
		FilmTick = FMath::FloorToInt(FilmClock * FilmFps);
		if (FilmClock * FilmFps >= FilmWarmFrames && (Before < 0.0f || Before * FilmFps < FilmWarmFrames))
		{
			UE_LOG(LogTemp, Display, TEXT("ColosseumFilm: the move starts"));
#if PLATFORM_WASM
			Shoot(TEXT("film_start"));   // a page shot: lines the page's video up with the film's time
#endif
		}
	}
	const int32 Frame = FilmTick - FilmWarmFrames;
	const float T = FMath::Max(Frame, 0) / FilmFps;
	AColosseumFigure::SetClockAll(GetWorld(), T);
	if (AColosseumCrowd* Crowd = Time ? Time->GetCrowd() : nullptr)
	{
		Crowd->SetFilmClock(Frame / FilmFps, Frame);   // its sway, gestures, mood and rising (the warm-up included)
	}
	if (T > Film.Last().Time || (FilmEnd >= 0.0f && T > FilmEnd))
	{
		FFileHelper::SaveStringToFile(Cues, *(FilmDir / TEXT("cues.csv")));
		if (Sound && bFilmRecording)
		{
			Sound->StopRecording(FilmDir);    // mix_ue.wav: the frames saved, from the first, one frame of audio each
		}
		UE_LOG(LogTemp, Display, TEXT("ColosseumFilm: done, %d frames"), Frame);
		Film.Empty();
		FPlatformMisc::RequestExit(false);
		return;
	}
	if (FilmTick == 0 || Frame == 0)
	{
		// the first events (a salute from the start) already hold through the warm-up, and the bout's clock
		// is not used before the film starts
		while (NextEvent < FilmEvents.Num() && FilmEvents[NextEvent].Key <= 0.0f)
		{
			FilmEvent(FilmEvents[NextEvent++].Value);
		}
	}
	if (Sound && Frame >= 0)
	{
		Sound->SetFilmClock(T);   // the herald and the salute
	}
	FString Fired;
	while (Frame >= 0 && NextEvent < FilmEvents.Num() && FilmEvents[NextEvent].Key <= T)
	{
		Fired += (Fired.IsEmpty() ? TEXT("") : TEXT(";")) + FilmEvents[NextEvent].Value;
		FilmEvent(FilmEvents[NextEvent++].Value);
	}

	int32 i = 0;
	while (i < Film.Num() - 2 && Film[i + 1].Time <= T)
	{
		++i;
	}
	const FFilmKey& A = Film[i];
	const FFilmKey& B = Film[i + 1];
	const float Span = FMath::Max(B.Time - A.Time, 0.001f);
	const float U = FMath::Clamp((T - A.Time) / Span, 0.0f, 1.0f);
	auto Curve = [&](FVector FFilmKey::* Member)
	{
		auto Tangent = [&](int32 k)
		{
			if (k <= 0 || k >= Film.Num() - 1 || (Film[k].*Member).Equals(Film[k - 1].*Member, 0.01)
				|| (Film[k + 1].*Member).Equals(Film[k].*Member, 0.01))
			{
				return FVector::ZeroVector;
			}
			return (Film[k + 1].*Member - Film[k - 1].*Member) / FMath::Max(Film[k + 1].Time - Film[k - 1].Time, 0.001f);
		};
		const float U2 = U * U, U3 = U2 * U;
		return (2.0f * U3 - 3.0f * U2 + 1.0f) * (A.*Member) + (U3 - 2.0f * U2 + U) * Span * Tangent(i)
			+ (-2.0f * U3 + 3.0f * U2) * (B.*Member) + (U3 - U2) * Span * Tangent(i + 1);
	};
	FStep Step;
	Step.Eye = Curve(&FFilmKey::Eye);
	Step.LookAt = Curve(&FFilmKey::LookAt);
	Step.Fov = FMath::Lerp(A.Fov, B.Fov, U * U * (3.0f - 2.0f * U));
	{
		// the roll as the positions, a curve through the keys (Catmull-Rom tangents), so banking never jerks
		auto Tangent = [&](int32 k)
		{
			return (k <= 0 || k >= Film.Num() - 1) ? 0.0f : (Film[k + 1].Roll - Film[k - 1].Roll) / FMath::Max(Film[k + 1].Time - Film[k - 1].Time, 0.001f);
		};
		const float U2 = U * U, U3 = U2 * U;
		Step.Roll = (2.0f * U3 - 3.0f * U2 + 1.0f) * A.Roll + (U3 - 2.0f * U2 + U) * Span * Tangent(i)
			+ (-2.0f * U3 + 3.0f * U2) * B.Roll + (U3 - U2) * Span * Tangent(i + 1);
	}

	const AColosseumArena* Arena = Time->GetArena();
	for (const FFilmFollow& W : FilmFollows)
	{
		if (!Arena || T < W.T0 || T > W.T1)
		{
			continue;
		}
		const FVector C = Arena->GetFightCentre(W.Bout);
		const FVector Here(C.X / 100.0, -C.Y / 100.0, 0.0);
		constexpr float Ease = 2.0f;
		const float W01 = FMath::Clamp(FMath::Min(T - W.T0, W.T1 - T) / Ease, 0.0f, 1.0f);
		const FVector Drift = (Here - W.From) * (W01 * W01 * (3.0f - 2.0f * W01));
		Step.LookAt += Drift;
		if (W.bEye)
		{
			Step.Eye += Drift;
		}
	}
	Place(Step);
	if (Frame >= 0)
	{
		// yaw: the camera's heading in Blender degrees (0 along +X, 90 along +Y), for panning the sound
		const FVector View = Step.LookAt - Step.Eye;
		const FVector C = Arena ? Arena->GetFightCentre() : FVector::ZeroVector;
		// where bouts 1-3 stand (bout 0 is fight_x/y), Blender metres: for checking the camera's follows
		FString Others;
		for (int32 b = 1; b < 4; ++b)
		{
			const FVector D = Arena ? Arena->GetFightCentre(b) : FVector::ZeroVector;
			Others += FString::Printf(TEXT("%.2f,%.2f,"), D.X / 100.0, -D.Y / 100.0);
		}
		Cues += FString::Printf(TEXT("%d,%.4f,%d,%.4f,%.4f,%d,%d,%.2f,%.2f,%.2f,%.1f,%.2f,%.2f,%s%s\n"), Frame, T, Time->IsPast() ? 1 : 0,
			Arena ? Arena->GetExcitement() : 0.0f, Arena ? Arena->GetWaveStrength() : 0.0f, Arena ? Arena->GetClashes() : 0,
			Arena ? Arena->GetHits() : 0, Step.Eye.X, Step.Eye.Y, Step.Eye.Z, FMath::RadiansToDegrees(FMath::Atan2(View.Y, View.X)),
			C.X / 100.0, -C.Y / 100.0, *Others, *Fired);
	}
	if (Sound && !bFilmRealTime && !bFilmRecording && Frame >= 0 && T >= FilmStart)
	{
		// from the first saved frame: this tick's audio is rendered after it (-DeterministicAudio, ue/film.sh)
		bFilmRecording = Sound->StartRecording();
	}
	if (!bFilmRealTime && Frame >= 0 && Frame % FilmStep == 0 && T >= FilmStart)
	{
		FScreenshotRequest::RequestScreenshot(FilmDir / FString::Printf(TEXT("frame.%05d.png"), Frame), false, false);
	}
}

void AColosseumGameMode::TickBench(float DeltaSeconds)
{
	if (StepIndex >= 0 && StepIndex < Steps.Num())
	{
		const FStep& S = Steps[StepIndex];
		if (!Time->IsReady() && !Time->IsSwitching())
		{
			return;
		}
		if (StepTime < WarmSeconds)
		{
			Place(S);   // again and again: at start the player is put back at its spawn point
		}
		StepTime += DeltaSeconds;
		const FString Tag = FString::Printf(TEXT("%s_%s%s%s"), *S.Name, S.bPast ? TEXT("past") : TEXT("ruin"), S.bGhosts ? TEXT("_ghosts") : TEXT(""),
			S.Quality < 3 ? *FString::Printf(TEXT("_q%d"), S.Quality) : TEXT(""));
		// -ColosseumBenchEarly=<s>: one more shot of each view <s> seconds after it was taken up (<Tag>_early), to see the
		// first frames after a turn (the fountain's paused live falls going on)
		if (EarlyShot > 0.f && !bEarlyShot && StepTime >= EarlyShot)
		{
			bEarlyShot = true;
			Shoot(Tag + TEXT("_early"));
		}
		if (StepTime < WarmSeconds)
		{
			return;
		}
		// -ColosseumBenchSettle (crowd38): a view is measured and taken only once no shader or texture is compiling and
		// no texture is streaming in, and 3 s after that (at most 180 s of waiting for the first view, 20 s for the
		// others), so no placeholder shows
		static const bool bSettle = FParse::Param(FCommandLine::Get(), TEXT("ColosseumBenchSettle"));
		static int32 SettleStep = -1;
		static float SettleWaited = 0.0f;
		static bool bSettledOnce = false;
		if (bSettle && SettleStep != StepIndex)
		{
			int32 Busy = IStreamingManager::Get().GetNumWantingResources();
#if WITH_EDITOR
			Busy += GShaderCompilingManager ? GShaderCompilingManager->GetNumRemainingJobs() : 0;
			Busy += FTextureCompilingManager::Get().GetNumRemainingTextures();
#endif
			if (Busy > 0 && SettleWaited < (bSettledOnce ? 20.0f : 180.0f))
			{
				SettleWaited += DeltaSeconds;
				StepTime = WarmSeconds - 3.0f;   // placed again, and 3 s more once all is in
				return;
			}
			UE_LOG(LogTemp, Display, TEXT("UE_RUN SETTLED %s after %.1f s (%d busy)"), *Tag, SettleWaited, Busy);
			SettleStep = StepIndex;
			SettleWaited = 0.0f;
			bSettledOnce = true;
			StepTime = WarmSeconds - 3.0f;
			return;
		}
		if (S.bSwitch)
		{
			if (SwitchShot == 0)
			{
				Time->Switch();
			}
			if (bSaveSwitch && SwitchShot < 240)
			{
				Shoot(FString::Printf(TEXT("%s_%03d"), *S.Name, SwitchShot));
			}
			if (++SwitchShot < 20 || Time->IsSwitching() || StepTime < WarmSeconds + 5.0f)
			{
				return;
			}
		}
		else if (StepTime < WarmSeconds + MeasureSeconds)
		{
			// -ColosseumBenchProfile: one GPU profile per view, halfway through its measuring (the pass table goes to the log;
			// the profiled frames slow the means, so take the timings from a run without it)
			if (bProfile && !bProfiled && StepTime > WarmSeconds + 0.5f * MeasureSeconds)
			{
				bProfiled = true;
				UE_LOG(LogTemp, Display, TEXT("UE_RUN PROFILE %s"), *Tag);
				GEngine->Exec(GetWorld(), TEXT("ProfileGPU"));
				return;
			}
			++Frames;
			FrameSum += DeltaSeconds;
			GpuSum += FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles(0));
			GameSum += FPlatformTime::ToMilliseconds(GGameThreadTime);
			RenderSum += FPlatformTime::ToMilliseconds(GRenderThreadTime);
			return;
		}
		else if (!bShot)
		{
			bShot = true;
			Report += FString::Printf(TEXT("%s,%s,%d,%d,%.1f,%.2f,%.2f,%.2f,%.2f\n"), *S.Name, S.bPast ? TEXT("past") : TEXT("ruin"), S.bGhosts, S.Quality, Frames / FrameSum,
				1000.0 * FrameSum / Frames, GpuSum / Frames, GameSum / Frames, RenderSum / Frames);
			UE_LOG(LogTemp, Display, TEXT("UE_RUN VIEW %s fps=%.1f frame_ms=%.2f gpu_ms=%.2f game_ms=%.2f render_ms=%.2f"), *Tag, Frames / FrameSum, 1000.0 * FrameSum / Frames,
				GpuSum / Frames, GameSum / Frames, RenderSum / Frames);
			Shoot(Tag);
			return;
		}
		else if (StepTime < WarmSeconds + MeasureSeconds + (PLATFORM_WASM ? 2.0f : 0.5f))
		{
			return;
		}
	}
	if (++StepIndex >= Steps.Num())
	{
		FFileHelper::SaveStringToFile(Report, *(BenchDir / TEXT("bench.csv")));
		UE_LOG(LogTemp, Display, TEXT("Colosseum bench:\n%s"), *Report);
		BenchDir.Empty();
#if !PLATFORM_WASM
		FPlatformMisc::RequestExit(false);   // the browser version stays on its last view: the web harness ends the run
#endif
		return;
	}
	StepTime = 0.0f;
	Frames = 0;
	FrameSum = GpuSum = GameSum = RenderSum = 0.0;
	bShot = false;
	bProfiled = false;
	bEarlyShot = false;
	SwitchShot = 0;
	if (!Steps[StepIndex].Exec.IsEmpty())
	{
		TArray<FString> Commands;
		Steps[StepIndex].Exec.ParseIntoArray(Commands, TEXT("\n"));
		for (const FString& Command : Commands)
		{
			GEngine->Exec(GetWorld(), *Command);
		}
	}
	Time->SetPast(Steps[StepIndex].bPast);
	Time->SetGhosts(Steps[StepIndex].bGhosts);
	SetQuality(Steps[StepIndex].Quality);
	Place(Steps[StepIndex]);
}

