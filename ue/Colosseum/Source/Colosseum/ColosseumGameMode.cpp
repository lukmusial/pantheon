#include "ColosseumGameMode.h"

#include "ColosseumCrowd.h"
#include "ColosseumTime.h"
#include "Components/InputComponent.h"
#include "EngineUtils.h"
#include "GameFramework/DefaultPawn.h"
#include "GameFramework/GameUserSettings.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RHI.h"
#include "RHIStats.h"
#include "UnrealClient.h"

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

void AColosseumGameMode::RestartPlayer(AController* NewPlayer)
{
	const FVector Eye = ToUnreal(FVector(-20.0, -4.0, 1.7));
	RestartPlayerAtTransform(NewPlayer, FTransform((ToUnreal(FVector(30.0, 12.0, 14.0)) - Eye).Rotation(), Eye));
}

void AColosseumGameMode::BeginPlay()
{
	Super::BeginPlay();
	Time = GetWorld()->SpawnActor<AColosseumTime>();
	// the Pantheon app's "smooth": high, 50 % internal resolution
	if (UGameUserSettings* Settings = UGameUserSettings::GetGameUserSettings())
	{
		Settings->SetOverallScalabilityLevel(2);
		Settings->ApplyNonResolutionSettings();
	}
	SetCVar(TEXT("r.ScreenPercentage"), 50.0f);
	SetCVar(TEXT("r.Lumen.ScreenProbeGather.DownsampleFactor"), 12.0f);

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
	if (!FParse::Value(FCommandLine::Get(), TEXT("ColosseumBench="), BenchDir))
	{
		Time->SetPast(true);
		Time->SetGhosts(true);
		return;
	}
	SetCVar(TEXT("r.VSync"), 0.0f);
	SetCVar(TEXT("t.MaxFPS"), 0.0f);
	FString ViewFile;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumViews="), ViewFile))
	{
		// one view a line: name past|ruin ghosts(0/1) eye x y z, target x y z (Blender metres), field of view[, quality 1-3]
		TArray<FString> Lines;
		FFileHelper::LoadFileToStringArray(Lines, *ViewFile);
		for (const FString& Line : Lines)
		{
			TArray<FString> W;
			const int32 N = Line.ParseIntoArrayWS(W);
			if ((N == 10 || N == 11) && !Line.StartsWith(TEXT("#")))
			{
				FStep Step{W[0], FVector(FCString::Atod(*W[3]), FCString::Atod(*W[4]), FCString::Atod(*W[5])),
					FVector(FCString::Atod(*W[6]), FCString::Atod(*W[7]), FCString::Atod(*W[8])), W[1] == TEXT("past"), W[2] == TEXT("1")};
				Step.Fov = FCString::Atof(*W[9]);
				Step.Quality = N == 11 ? FCString::Atoi(*W[10]) : 3;   // optional: the crowd's quality, 1-3
				Steps.Add(Step);
			}
		}
		Report = TEXT("view,state,ghosts,quality,fps,frame_ms,gpu_ms\n");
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
	Report = TEXT("view,state,ghosts,quality,fps,frame_ms,gpu_ms\n");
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
		PC->SetControlRotation((ToUnreal(Step.LookAt) - Eye).Rotation());
	}
}

void AColosseumGameMode::Shoot(const FString& Name) const
{
	FScreenshotRequest::RequestScreenshot(BenchDir / Name + TEXT(".png"), false, false);
}

void AColosseumGameMode::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!BenchDir.IsEmpty())
	{
		TickBench(DeltaSeconds);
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
		if (StepTime < WarmSeconds)
		{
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
			++Frames;
			FrameSum += DeltaSeconds;
			GpuSum += FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles(0));
			return;
		}
		else if (!bShot)
		{
			bShot = true;
			Report += FString::Printf(TEXT("%s,%s,%d,%d,%.1f,%.2f,%.2f\n"), *S.Name, S.bPast ? TEXT("past") : TEXT("ruin"), S.bGhosts, S.Quality, Frames / FrameSum,
				1000.0 * FrameSum / Frames, GpuSum / Frames);
			Shoot(Tag);
			return;
		}
		else if (StepTime < WarmSeconds + MeasureSeconds + 0.5f)
		{
			return;
		}
	}
	if (++StepIndex >= Steps.Num())
	{
		FFileHelper::SaveStringToFile(Report, *(BenchDir / TEXT("bench.csv")));
		UE_LOG(LogTemp, Display, TEXT("Colosseum bench:\n%s"), *Report);
		BenchDir.Empty();
		FPlatformMisc::RequestExit(false);
		return;
	}
	StepTime = 0.0f;
	Frames = 0;
	FrameSum = GpuSum = 0.0;
	bShot = false;
	SwitchShot = 0;
	Time->SetPast(Steps[StepIndex].bPast);
	Time->SetGhosts(Steps[StepIndex].bGhosts);
	SetQuality(Steps[StepIndex].Quality);
	Place(Steps[StepIndex]);
}
