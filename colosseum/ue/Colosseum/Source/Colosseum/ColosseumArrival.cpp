#include "ColosseumArrival.h"

#include "ColosseumArena.h"
#include "ColosseumFigure.h"
#include "ColosseumSound.h"
#include "ColosseumTime.h"
#include "ColosseumVisitor.h"
#include "Monuments.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/World.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformMisc.h"
#include "HAL/PlatformTime.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "UnrealClient.h"

AColosseumArrival::AColosseumArrival()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PostPhysics;
}

bool AColosseumArrival::Wanted()
{
	const TCHAR* Cmd = FCommandLine::Get();
	FString Unused;
	return !FParse::Param(Cmd, TEXT("ColosseumNoArrival")) && !FParse::Param(Cmd, TEXT("ColosseumTour")) &&
		!FParse::Param(Cmd, TEXT("ColosseumTrace")) && !FParse::Value(Cmd, TEXT("ColosseumShots="), Unused) &&
		!FParse::Value(Cmd, TEXT("ColosseumInvaderTour="), Unused) && !FParse::Value(Cmd, TEXT("ColosseumWalkTest="), Unused);
}

FTransform AColosseumArrival::StartTransform()
{
	// the eye a little high: the visitor settles onto the passage's floor
	const FVector Eye = Monuments::FromBlender(FVector(-(ArenaA + StartBack), 0.0, 1.9));
	return FTransform(FRotator::ZeroRotator, Eye - FVector(0.0, 0.0, AColosseumVisitor::Eye));
}

void AColosseumArrival::BeginPlay()
{
	Super::BeginPlay();
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumArrivalTest="), TestDir))
	{
		IFileManager::Get().MakeDirectory(*TestDir, true);
		Csv = TEXT("time,real,phase,x,y,z,zone,distance,excitement,crowd_level,cheer_share,state,frame_ms\n");
	}
}

AColosseumArrival::EZone AColosseumArrival::Where(double& Distance) const
{
	Distance = 0.0;
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	if (!Pawn)
	{
		return EZone::Elsewhere;
	}
	const FVector M = Monuments::ToBlender(Pawn->GetActorLocation());
	const double Feet = M.Z - AColosseumVisitor::HalfHeight / 100.0;
	if (Feet < -1.0 || Feet > 2.5)
	{
		return EZone::Elsewhere;    // in the cellars, up in the seats or flying
	}
	if (FMath::Square(M.X / ArenaA) + FMath::Square(M.Y / ArenaB) <= 1.0)
	{
		return EZone::Sand;
	}
	if (M.X < -ArenaA && M.X > -PassageEnd && FMath::Abs(M.Y) < PassageHalfWidth)
	{
		Distance = -ArenaA - M.X;
		return EZone::Passage;
	}
	return EZone::Elsewhere;
}

float AColosseumArrival::CheerFor(double Distance)
{
	// a murmur far back in the passage (the arena's resting 0.12), rising to a cheer at the edge (0.8: AColosseumSound
	// mixes 93 % cheering into the bed and plays it at full level; the crowd stands and waves)
	const float S = FMath::SmoothStep(0.0f, 1.0f, 1.0f - float(Distance / CheerMetres));
	return 0.12f + 0.68f * S;
}

void AColosseumArrival::Event(const FString& What)
{
	const FString Line = FString::Printf(TEXT("%.2f %s"), Clock, *What);
	UE_LOG(LogTemp, Display, TEXT("ColosseumArrival: %s"), *Line);
	if (!TestDir.IsEmpty())
	{
		Events += Line + TEXT("\n");
		Times.Add(What, Clock);
	}
}

void AColosseumArrival::Begin()
{
	State = EState::Playing;
	SinceSand = 0.0f;
	Step = 0;
	++Plays;
	Event(FString::Printf(TEXT("sand %d"), Plays));
}

void AColosseumArrival::TickPlaying()
{
	AColosseumArena* Arena = Time.IsValid() ? Time->GetArena() : nullptr;
	AColosseumSound* S = Sound.Get();
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	const APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	if (Step == 0)
	{
		// one roar from the seats nearest the gate as the visitor comes out, then the crowd settles for the herald
		if (S && Pawn)
		{
			S->Roar(Pawn->GetActorLocation());
		}
		Event(FString::Printf(TEXT("roar %d"), Plays));
		++Step;
	}
	if (Arena && SinceSand < 4.0f)
	{
		Arena->SetExcitement(FMath::Lerp(1.0f, 0.3f, FMath::SmoothStep(0.0f, 4.0f, SinceSand)));
	}
	if (Step == 1 && SinceSand >= HeraldAt)
	{
		const bool bSpeaks = S && S->Announce();
		const float Herald = bSpeaks ? S->GetHeraldSeconds() : 0.0f;
		EmperorAt = HeraldAt + Herald + 0.3f;
		RaiseAt = EmperorAt + 1.5f;
		VoicesAt = RaiseAt + 0.15f;   // "Ave!" as the weapons reach the top
		FightsAt = RaiseAt + 2.0f;    // the call: the weapons come down once the shout is over (AColosseumArena::StartBout)
		Event(FString::Printf(TEXT("herald %d"), Plays));
		Event(FString::Printf(TEXT("herald length %.2f s"), Herald));
		++Step;
	}
	if (Step == 2 && SinceSand >= EmperorAt)
	{
		AColosseumFigure::SaluteAll(GetWorld());    // Hadrian raises his hand
		Event(FString::Printf(TEXT("emperor %d"), Plays));
		++Step;
	}
	if (Step == 3 && SinceSand >= RaiseAt)
	{
		if (Arena)
		{
			Arena->SetSaluteRaised(true);           // the eight raise their weapons to him; the crowd answers
		}
		Event(FString::Printf(TEXT("gladiators %d"), Plays));
		++Step;
	}
	if (Step == 4 && SinceSand >= VoicesAt)
	{
		if (S)
		{
			S->Salute();                             // "Ave, Imperator, morituri te salutant"
		}
		Event(FString::Printf(TEXT("salute voices %d"), Plays));
		++Step;
	}
	if (Step == 5 && SinceSand >= FightsAt)
	{
		if (Arena)
		{
			Arena->ResumeProgramme();
		}
		Event(FString::Printf(TEXT("fights %d"), Plays));
		State = EState::Done;
	}
}

void AColosseumArrival::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Clock += DeltaSeconds;
	AColosseumArena* Arena = Time.IsValid() ? Time->GetArena() : nullptr;
	if (!Time.IsValid() || !Arena)
	{
		return;
	}
	if (!bSettled)
	{
		// the passage's floor is in the past's level, streamed in after the visitor is placed: until it is there
		// (and half a second more for its collision) the visitor waits at the start instead of falling through (only for
		// the shown state: the web loads the other one after the page's ready, AColosseumTime)
		APlayerController* PC = GetWorld()->GetFirstPlayerController();
		ACharacter* Visitor = PC ? Cast<ACharacter>(PC->GetPawn()) : nullptr;
		if (!Visitor)
		{
			return;
		}
		ReadyFor = Time->IsShownReady() ? ReadyFor + DeltaSeconds : 0.0f;
		if (ReadyFor < 0.5f)
		{
			Visitor->GetCharacterMovement()->SetMovementMode(MOVE_None);
			Visitor->SetActorLocation(StartTransform().GetLocation());
			return;
		}
		Visitor->GetCharacterMovement()->SetMovementMode(MOVE_Falling);
		bSettled = true;
		Event(TEXT("settled"));
	}
	double D = 0.0;
	const EZone Zone = Where(D);
	ElsewhereFor = Zone == EZone::Elsewhere ? ElsewhereFor + DeltaSeconds : 0.0f;
	switch (State)
	{
	case EState::Waiting:
		if (Zone == EZone::Passage && Time->IsPast())
		{
			Arena->SetExcitement(CheerFor(D));
		}
		else if (Zone == EZone::Sand && Time->IsPast() && Time->HasGhosts() && !Time->IsSwitching())
		{
			Begin();
		}
		else if (ElsewhereFor > 1.0f)
		{
			// gone another way: the games start on their own, as without the arrival
			Arena->ResumeProgramme(true);
			State = EState::Done;
			Event(TEXT("released"));
		}
		break;
	case EState::Playing:
		if (Arena->IsPaused())
		{
			break;     // (switched to today, or the ghosts off: the greeting goes on with the arena)
		}
		SinceSand += DeltaSeconds;
		TickPlaying();
		break;
	case EState::Done:
		if (Zone == EZone::Passage && D >= RearmMetres)
		{
			// walked back out: the games end their round and wait on the line for the next arrival
			Arena->HoldProgramme();
			State = EState::Waiting;
			Event(TEXT("rearmed"));
		}
		break;
	}
	if (!TestDir.IsEmpty())
	{
		TickTest(DeltaSeconds);
	}
}

void AColosseumArrival::Shoot(const FString& Name)
{
	if (!Shot.Contains(Name))
	{
		Shot.Add(Name);
		FScreenshotRequest::RequestScreenshot(TestDir / Name + TEXT(".png"), false, false);
		Event(TEXT("still ") + Name);
	}
}

void AColosseumArrival::TickTest(float DeltaSeconds)
{
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	APawn* Pawn = PC ? PC->GetPawn() : nullptr;
	AColosseumArena* Arena = Time->GetArena();
	if (!PC || !Pawn)
	{
		return;
	}
	PhaseTime += DeltaSeconds;
	double D = 0.0;
	const EZone Zone = Where(D);
	const FVector M = Monuments::ToBlender(Pawn->GetActorLocation());
	const auto Next = [this](const TCHAR* What)
	{
		++Phase;
		PhaseTime = 0.0f;
		Event(FString::Printf(TEXT("test phase %d: %s"), Phase, What));
	};
	// along the passage's axis (y = 0): a switch can set the visitor down a little to one side
	const auto Walk = [Pawn, &M](double Dir) { Pawn->AddMovementInput(FVector(Dir, FMath::Clamp(M.Y, -1.0, 1.0), 0.0).GetSafeNormal(), 1.0f); };
	const auto Look = [PC](const FVector& BlenderAt)
	{
		const FVector From = PC->PlayerCameraManager ? PC->PlayerCameraManager->GetCameraLocation() : PC->GetPawn()->GetActorLocation();
		PC->SetControlRotation((Monuments::FromBlender(BlenderAt) - From).Rotation());
	};
	const FVector Box(0.0, -26.655, 6.2);    // Hadrian's head in the box
	const float FrameMs = FApp::GetDeltaTime() * 1000.0f;
	if (AColosseumVisitor* Visitor = Cast<AColosseumVisitor>(Pawn))
	{
		Visitor->bShowHelp = false;    // the stills without the help
	}
	switch (Phase)
	{
	case 0:   // the start: wait for the world to load and the first frames to settle
		if (Clock > 8.0f && Time->IsReady())
		{
			PC->SetControlRotation(FRotator::ZeroRotator);
			Shoot(TEXT("start"));
			if (Sound.IsValid())
			{
				bRecording = Sound->StartRecording();
			}
			RecordStart = FPlatformTime::Seconds();
			Next(TEXT("walk in"));
		}
		break;
	case 1:   // along the passage onto the sand, 4 m in
		Walk(1.0);
		WalkFrameMs += FrameMs;
		++WalkFrames;
		if (Zone == EZone::Passage && D <= StartBack * 0.5)
		{
			Shoot(TEXT("half"));
		}
		if (Zone == EZone::Passage && D <= 0.4)
		{
			Shoot(TEXT("edge"));
		}
		if (Zone == EZone::Sand && SandAt < 0.0f)
		{
			SandAt = Clock;
		}
		if (M.X >= -ArenaA + 4.0 || PhaseTime > 40.0f)
		{
			Next(TEXT("stand and watch"));
		}
		break;
	case 2:   // watch the box, the stills of the salute
		if (PhaseTime < 1.0f)
		{
			Look(Box);
		}
		if (State == EState::Playing && Step >= 2 && SinceSand >= HeraldAt + 4.0f && SinceSand < EmperorAt)
		{
			Shoot(TEXT("herald"));                   // the herald speaking, the crowd quiet, the box ahead
		}
		if (State == EState::Playing && SinceSand >= RaiseAt + 1.0f && RaiseAt > 0.0f)
		{
			Shoot(TEXT("salute"));
		}
		if (State == EState::Playing && SinceSand >= RaiseAt + 1.3f && RaiseAt > 0.0f && PC->PlayerCameraManager && Arena)
		{
			// closer: the box and the line of the eight before it
			Look((Monuments::ToBlender(Arena->GetFightCentre(-1)) + FVector(0.0, 0.0, 1.5) + Box) * 0.5);
			PC->PlayerCameraManager->SetFOV(28.0f);
		}
		if (State == EState::Playing && SinceSand >= RaiseAt + 1.7f && RaiseAt > 0.0f)
		{
			Shoot(TEXT("salute_box"));
		}
		if (State == EState::Done && PC->PlayerCameraManager)
		{
			PC->PlayerCameraManager->UnlockFOV();
		}
		if ((State == EState::Done && Times.Contains(TEXT("fights 1")) && Clock > Times[TEXT("fights 1")] + 3.0f) || PhaseTime > 90.0f)
		{
			if (bRecording && Sound.IsValid())
			{
				Sound->StopRecording(TestDir);
				bRecording = false;
				Event(TEXT("recording stopped"));
			}
			PlaysBefore = Plays;
			Time->Switch();
			Next(TEXT("switch to today"));
		}
		break;
	case 3:
		if (!Time->IsSwitching() && !Time->IsPast() && PhaseTime > 2.0f)
		{
			Time->Switch();
			Next(TEXT("switch back to 130 AD"));
		}
		break;
	case 4:
		if (!Time->IsSwitching() && Time->IsPast() && PhaseTime > 2.0f)
		{
			Next(TEXT("step back into the passage"));
		}
		break;
	case 5:
		Walk(-1.0);
		if ((Zone == EZone::Passage && D >= 5.0) || PhaseTime > 15.0f)
		{
			Next(TEXT("onto the sand again"));
		}
		break;
	case 6:
		Walk(1.0);
		if (M.X >= -ArenaA + 3.0 || PhaseTime > 15.0f)
		{
			Event(Plays == PlaysBefore ? TEXT("check: no replay after the switches and the step back") : TEXT("check FAILED: replayed"));
			Next(TEXT("walk back out along the passage"));
		}
		break;
	case 7:
		Walk(-1.0);
		if ((Zone == EZone::Passage && D >= RearmMetres + 2.0) || PhaseTime > 25.0f)
		{
			Next(TEXT("wait for the games to be held"));
		}
		break;
	case 8:
		if ((Arena && Arena->IsProgrammeHeld()) || PhaseTime > 45.0f)
		{
			Event(Arena && Arena->IsProgrammeHeld() ? TEXT("check: games held") : TEXT("check FAILED: games not held"));
			PC->SetControlRotation(FRotator::ZeroRotator);
			Next(TEXT("walk in again"));
		}
		break;
	case 9:
		Walk(1.0);
		if (M.X >= -ArenaA + 4.0 || PhaseTime > 25.0f)
		{
			Next(TEXT("wait for the second herald"));
		}
		break;
	case 10:
		if ((State == EState::Playing && Step >= 2 && SinceSand > HeraldAt + 2.0f) || PhaseTime > 20.0f)
		{
			Event(Plays == PlaysBefore + 1 ? TEXT("check: replayed after walking out") : TEXT("check FAILED: no replay"));
			Next(TEXT("done"));
		}
		break;
	case 11:
		if (PhaseTime > 1.0f)
		{
			FString Summary;
			const auto At = [this](const TCHAR* K) { const float* V = Times.Find(K); return V ? *V : -1.0f; };
			const float Sand = At(TEXT("sand 1"));
			Summary += FString::Printf(TEXT("walk in: %.2f s from the start to the sand, %.2f ms mean frame while walking (%d frames)\n"),
				Sand - At(TEXT("test phase 1: walk in")), WalkFrames ? WalkFrameMs / WalkFrames : 0.0f, WalkFrames);
			for (const TCHAR* K : {TEXT("roar 1"), TEXT("herald 1"), TEXT("emperor 1"), TEXT("gladiators 1"), TEXT("salute voices 1"), TEXT("fights 1"),
				TEXT("rearmed"), TEXT("sand 2"), TEXT("herald 2")})
			{
				Summary += FString::Printf(TEXT("%s: %.2f s after the first step on the sand\n"), K, At(K) >= 0.0f ? At(K) - Sand : -1.0f);
			}
			Summary += FString::Printf(TEXT("plays: %d\n"), Plays);
			FFileHelper::SaveStringToFile(Summary, *(TestDir / TEXT("summary.txt")));
			FFileHelper::SaveStringToFile(Events, *(TestDir / TEXT("events.txt")));
			FFileHelper::SaveStringToFile(Csv, *(TestDir / TEXT("arrival.csv")));
			FPlatformMisc::RequestExit(false);
			++Phase;
		}
		break;
	default:
		break;
	}
	RowTime += DeltaSeconds;
	if (RowTime >= 0.1f && Phase < 12)
	{
		RowTime = 0.0f;
		static const TCHAR* Zones[] = {TEXT("passage"), TEXT("sand"), TEXT("elsewhere")};
		static const TCHAR* States[] = {TEXT("waiting"), TEXT("playing"), TEXT("done")};
		Csv += FString::Printf(TEXT("%.2f,%.3f,%d,%.2f,%.2f,%.2f,%s,%.2f,%.3f,%.3f,%.3f,%s,%.2f\n"), Clock, RecordStart > 0.0 ? FPlatformTime::Seconds() - RecordStart : -1.0, Phase, M.X, M.Y, M.Z, Zones[uint8(Zone)],
			D, Arena ? Arena->GetExcitement() : 0.0f, Sound.IsValid() ? Sound->GetCrowdLevel() : 0.0f, Sound.IsValid() ? Sound->GetCheerShare() : 0.0f,
			States[uint8(State)], FrameMs);
	}
}
