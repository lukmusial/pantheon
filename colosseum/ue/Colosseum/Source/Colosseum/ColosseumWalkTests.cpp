#include "ColosseumWalkTests.h"

#include "ColosseumTime.h"
#include "ColosseumVisitor.h"
#include "Components/CapsuleComponent.h"
#include "Engine/World.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Monuments.h"
#include "MonumentsInvaders.h"
#include "MonumentsLeakTest.h"

using Monuments::FromBlender;
using Monuments::ToBlender;

namespace
{
	// blender/grid.py: the outer ellipse, the arena, ring offsets from the outer face (metres)
	constexpr double OuterA = 94.0, OuterB = 77.9;
	constexpr double ArenaA = 41.5, ArenaB = 24.0;
	constexpr int32 Bays = 80;

	/** Parameter t of the 80 pier centres: equal lengths along the outer ellipse (grid._bay_edges). */
	TArray<double> PierParameters()
	{
		constexpr int32 N = 20000;
		TArray<double> Run;
		Run.Add(0.0);
		FVector2D Last(OuterA, 0.0);
		for (int32 i = 1; i <= N; ++i)
		{
			const double T = 2.0 * PI * i / N;
			const FVector2D P(OuterA * FMath::Cos(T), OuterB * FMath::Sin(T));
			Run.Add(Run.Last() + FVector2D::Distance(P, Last));
			Last = P;
		}
		TArray<double> Out;
		int32 j = 0;
		for (int32 b = 0; b < Bays; ++b)
		{
			const double Want = Run.Last() * (b + 0.5) / Bays;
			while (Run[j + 1] < Want)
			{
				++j;
			}
			const double T0 = 2.0 * PI * j / N, T1 = 2.0 * PI * (j + 1) / N;
			Out.Add(T0 + (T1 - T0) * (Want - Run[j]) / (Run[j + 1] - Run[j]));
		}
		return Out;
	}

	/** A point Offset metres inside the outer face at parameter t (grid.at). */
	FVector At(double T, double Offset, double Z)
	{
		const double X = OuterA * FMath::Cos(T), Y = OuterB * FMath::Sin(T);
		FVector2D N(OuterB * FMath::Cos(T), OuterA * FMath::Sin(T));
		N.Normalize();
		return FVector(X - N.X * Offset, Y - N.Y * Offset, Z);
	}

	/** D metres out from the arena's edge, between the arena and the third wall (grid.cavea, d up to 38.5). */
	FVector Cavea(double T, double D, double Z)
	{
		const FVector A(ArenaA * FMath::Cos(T), ArenaB * FMath::Sin(T), Z);
		const FVector O = At(T, 14.0, Z);
		return A + (O - A) * (D / 38.5);
	}

	double OuterFactor(const FVector& B)
	{
		return FMath::Sqrt(FMath::Square(B.X / OuterA) + FMath::Square(B.Y / OuterB));
	}
}

AColosseumWalkTests::AColosseumWalkTests()
{
	PrimaryActorTick.bCanEverTick = true;
}

AColosseumVisitor* AColosseumWalkTests::Visitor() const
{
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	return PC ? Cast<AColosseumVisitor>(PC->GetPawn()) : nullptr;
}

FName AColosseumWalkTests::StateName() const
{
	return StateIndex == 0 ? AColosseumVisitor::Past : AColosseumVisitor::Ruin;
}

void AColosseumWalkTests::Say(const FString& Line)
{
	UE_LOG(LogMonuments, Display, TEXT("[walk] %s"), *Line);
	Monuments::AppendLine(Dir / TEXT("walk_test.txt"), Line);
}

void AColosseumWalkTests::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	AColosseumVisitor* V = Visitor();
	if (!V || !Time)
	{
		return;
	}
	switch (Phase)
	{
	case EPhase::Start:
	{
		IFileManager::Get().MakeDirectory(*Dir, true);
		IFileManager::Get().Delete(*(Dir / TEXT("walk_test.txt")));
		FString List = TEXT("reach,leak,switch,random");
		FParse::Value(FCommandLine::Get(), TEXT("ColosseumWalkTests="), List, false);
		TArray<FString> Names;
		List.ParseIntoArray(Names, TEXT(","));
		Tests = TSet<FString>(Names);
		Say(FString::Printf(TEXT("walk tests: %s"), *List));
		if (AMonumentsInvaders* Inv = V->GetInvaders())
		{
			Inv->bPersist = false;
			Inv->bFinding = false;
		}
		Phase = EPhase::Ready;
		break;
	}
	case EPhase::Ready:
		if ((StateName() == AColosseumVisitor::Past) != Time->IsPast())
		{
			V->RequestWorldState(StateName());
			ReadyFrames = 0;
			break;
		}
		if (!V->IsWorldReady() || ++ReadyFrames < 30)
		{
			break;
		}
		Say(FString::Printf(TEXT("==== %s"), *StateName().ToString()));
		Phase = EPhase::Reach;
		break;
	case EPhase::Reach:
		if (Tests.Contains(TEXT("reach")) || Tests.Contains(TEXT("random")))
		{
			RunReachTest();
		}
		Phase = EPhase::Leak;
		break;
	case EPhase::Leak:
		if (Tests.Contains(TEXT("leak")))
		{
			RunLeakTest();
		}
		if (Tests.Contains(TEXT("probe")))
		{
			RunProbe();
		}
		Phase = EPhase::Switch;
		Item = -1;
		break;
	case EPhase::Switch:
		if (!Tests.Contains(TEXT("switch")) || TickSwitch(DeltaSeconds))
		{
			Phase = EPhase::Random;
			Item = -1;
		}
		break;
	case EPhase::Random:
		if (!Tests.Contains(TEXT("random")) || TickRandom(DeltaSeconds))
		{
			Phase = EPhase::NextState;
		}
		break;
	case EPhase::NextState:
		if (++StateIndex < 2)
		{
			Phase = EPhase::Ready;
			ReadyFrames = 0;
		}
		else
		{
			Say(FString::Printf(TEXT("switch and random places: %d pass, %d fail"), Passed, Failed));
			Say(TEXT("walk tests: done"));
			Phase = EPhase::Done;
			FPlatformMisc::RequestExit(false);
		}
		break;
	default:
		break;
	}
}

void AColosseumWalkTests::RunReachTest()
{
	AColosseumVisitor* V = Visitor();
	const float R = V->GetCapsuleComponent()->GetScaledCapsuleRadius(), HH = V->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	Monuments::FReachOptions O;
	O.Spacing = 50.0f;
	O.StepUp = V->GetCharacterMovement()->MaxStepHeight;
	O.MaxDrop = 150.0f;
	float Spacing = O.Spacing;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumReachSpacing="), Spacing);
	O.Spacing = Spacing;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumReachThreads="), O.Threads);
	// a visitor may jump down any height (no fall damage); the default counts only drops one can climb back up
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumReachDrop="), O.MaxDrop);
	// the building, the piazza round it, the fountain, the Colossus and the Arch of Constantine
	O.Bounds = FBox(FromBlender(FVector(-190.0, 115.0, -50.0)), FromBlender(FVector(200.0, -115.0, 200.0)));
	O.Bounds = FBox(O.Bounds.Min.ComponentMin(O.Bounds.Max), O.Bounds.Min.ComponentMax(O.Bounds.Max));
	// from the start: the first viewpoint of this state
	V->GoTo(FMath::Max(V->FindViewpoint(V->Viewpoints[0].Name), 0));
	O.Starts.Add(V->GetActorLocation() - FVector(0.0, 0.0, HH));
	O.Ignore = V;
	Monuments::FReachResult& Out = Reach[StateIndex];
	Monuments::RunReach(GetWorld(), R, HH, O, Out);
	const FString Csv = Dir / FString::Printf(TEXT("reach_%s.csv"), *StateName().ToString());
	Out.Save(Csv);
	// heights: how many places at each storey
	int32 Below = 0, Ground = 0, Mid = 0, High = 0, Top = 0, Outside = 0;
	for (const FVector& F : Out.Feet)
	{
		const FVector B = ToBlender(F);
		if (OuterFactor(B) > 1.02)
		{
			++Outside;
		}
		else if (B.Z < -0.6)
		{
			++Below;
		}
		else if (B.Z < 5.0)
		{
			++Ground;
		}
		else if (B.Z < 15.0)
		{
			++Mid;
		}
		else if (B.Z < 30.0)
		{
			++High;
		}
		else
		{
			++Top;
		}
	}
	Say(FString::Printf(TEXT("reach %s: %d places in %.0f s%s (outside %d; inside below the arena floor %d, ground %d, 5-15 m %d, 15-30 m %d, above 30 m %d), %s"),
		*StateName().ToString(), Out.Feet.Num(), Out.Seconds, Out.bLimit ? TEXT(" LIMIT") : TEXT(""), Outside, Below, Ground, Mid, High, Top, *Csv));
	for (const FMonumentsViewpoint& P : V->Viewpoints)
	{
		if (P.State != StateName() || P.bFly)
		{
			continue;
		}
		const int32 N = Out.Nearest(FromBlender(P.Position) - FVector(0.0, 0.0, 150.0), 150.0f, 300.0f);
		Say(FString::Printf(TEXT("  viewpoint %-14s %s"), *P.Name, N >= 0 ? *FString::Printf(TEXT("reached (%.2f, %.2f, %.2f)"), ToBlender(Out.Feet[N]).X,
			ToBlender(Out.Feet[N]).Y, ToBlender(Out.Feet[N]).Z) : TEXT("NOT REACHED")));
	}
	if (const AMonumentsInvaders* Inv = V->GetInvaders())
	{
		int32 Ok = 0, Count = 0;
		for (const FMonumentsInvader& I : Inv->GetInvaders())
		{
			if (I.State != StateName())
			{
				continue;
			}
			++Count;
			const int32 N = I.bFly ? -1 : Out.Nearest(I.From, 60.0f, 60.0f);
			Ok += N >= 0 ? 1 : 0;
			Say(FString::Printf(TEXT("  invader %-14s %s"), *I.Name, I.bFly ? TEXT("flying (not on foot)") : N >= 0 ? TEXT("reached on foot") : TEXT("NOT REACHED ON FOOT")));
		}
		Say(FString::Printf(TEXT("  invaders of %s reached on foot: %d of %d"), *StateName().ToString(), Ok, Count));
	}
}

void AColosseumWalkTests::RunLeakTest()
{
	AColosseumVisitor* V = Visitor();
	const float R = V->GetCapsuleComponent()->GetScaledCapsuleRadius(), HH = V->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const TArray<double> Piers = PierParameters();
	TArray<Monuments::FLeakSeed> Seeds;
	for (int32 b = 0; b < Bays; ++b)
	{
		const double T = Piers[b];
		for (const double Z : {3.0, 15.0, 27.0})
		{
			Seeds.Add({FString::Printf(TEXT("outer pier %d"), b), At(T, 1.35, Z)});
		}
		Seeds.Add({FString::Printf(TEXT("attic %d"), b), At(T, 1.0, 41.0)});
		for (const double Z : {3.0, 15.0})
		{
			Seeds.Add({FString::Printf(TEXT("second wall pier %d"), b), At(T, 7.4 + 1.05, Z)});
			Seeds.Add({FString::Printf(TEXT("third wall pier %d"), b), At(T, 14.0 + 0.9, Z)});
		}
		Seeds.Add({FString::Printf(TEXT("radial wall %d"), b), Cavea(T, 30.0, 3.0)});
		Seeds.Add({FString::Printf(TEXT("podium wall %d"), b), Cavea(T, 0.45, 1.6)});
	}
	Monuments::FLeakOptions O;
	O.CellLimit = 400000;
	O.EnclosedWithin = 300.0f;
	O.MinZ = -1500.0f;
	O.MaxZ = 6000.0f;
	O.Ignore = V;
	O.OpenSpace = [](const FVector& B) -> const TCHAR*
	{
		if (B.Z > 52.0)
		{
			return TEXT("the open air above");
		}
		if (FMath::Square(B.X / (ArenaA * 0.97)) + FMath::Square(B.Y / (ArenaB * 0.97)) < 1.0 && B.Z > -7.0 && B.Z < 6.0)
		{
			return TEXT("the arena");
		}
		if (OuterFactor(B) > 1.03 && B.Z > -0.3)
		{
			return TEXT("the open air outside");
		}
		return nullptr;
	};
	const double T10 = Piers[10];
	O.SelfTests.Add(MakeTuple(FString(TEXT("into the outer pier of bay 10")), At(T10, -1.5, 3.0), At(T10, 1.35, 3.0), true));
	O.SelfTests.Add(MakeTuple(FString(TEXT("across the open arena")), FVector(-3.0, 0.0, 2.0), FVector(3.0, 0.0, 2.0), false));
	const int32 Leaks = Monuments::RunLeakTest(GetWorld(), R, HH, Seeds, O, Dir / FString::Printf(TEXT("leak_%s.txt"), *StateName().ToString()),
		FString::Printf(TEXT("leak test, %s"), *StateName().ToString()));
	Say(FString::Printf(TEXT("leak %s: %s (leak_%s.txt)"), *StateName().ToString(), Leaks == 0 ? TEXT("no leaks") : Leaks < 0 ? TEXT("SELF-TEST FAILED")
		: *FString::Printf(TEXT("%d LEAKS"), Leaks), *StateName().ToString()));
}

void AColosseumWalkTests::RunProbe()
{
	FString File;
	TArray<FString> Lines, Out;
	if (!FParse::Value(FCommandLine::Get(), TEXT("ColosseumProbe="), File) || !FFileHelper::LoadFileToStringArray(Lines, *File))
	{
		Say(TEXT("probe: no file (-ColosseumProbe=)"));
		return;
	}
	FCollisionQueryParams Params(TEXT("ColosseumProbe"), true, Visitor());
	for (const FString& Raw : Lines)
	{
		TArray<FString> F;
		Raw.TrimStartAndEnd().ParseIntoArrayWS(F);
		if (F.Num() >= 7 && F[0] == TEXT("walk"))
		{
			// walk <name> x0 y0 z0 x1 y1: the reach flood's steps (25 cm) from feet at the first point towards the second
			const Monuments::FCapsuleProbe Probe = Visitor()->MakeProbe();
			FVector Feet = FromBlender(FVector(FCString::Atod(*F[2]), FCString::Atod(*F[3]), FCString::Atod(*F[4])));
			const FVector Goal = FromBlender(FVector(FCString::Atod(*F[5]), FCString::Atod(*F[6]), 0.0));
			FString Trail;
			const int32 N = FMath::CeilToInt(FVector::Dist2D(Feet, Goal) / 25.0);
			const FVector2D From(Feet);
			for (int32 k = 1; k <= N; ++k)
			{
				const FVector2D T = FMath::Lerp(From, FVector2D(Goal), static_cast<double>(k) / N);
				FVector Next;
				FString Why;
				if (!Monuments::ReachStep(Probe, Feet, T, Visitor()->GetCharacterMovement()->MaxStepHeight, 150.0f, Next, &Why))
				{
					Trail += FString::Printf(TEXT(" | STOP at %s: %s"), *ToBlender(FVector(T.X, T.Y, Feet.Z)).ToString(), *Why);
					break;
				}
				Feet = Next;
				Trail += FString::Printf(TEXT(" %.2f"), Feet.Z / 100.0);
			}
			Out.Add(FString::Printf(TEXT("walk %s:%s"), *F[1], *Trail));
			continue;
		}
		if (F.Num() < 7 || F[0].StartsWith(TEXT("#")))
		{
			continue;
		}
		const FVector A = FromBlender(FVector(FCString::Atod(*F[1]), FCString::Atod(*F[2]), FCString::Atod(*F[3])));
		const FVector B = FromBlender(FVector(FCString::Atod(*F[4]), FCString::Atod(*F[5]), FCString::Atod(*F[6])));
		FHitResult Hit;
		if (GetWorld()->LineTraceSingleByChannel(Hit, A, A + (B - A).GetSafeNormal() * 50000.0, ECC_Visibility, Params))
		{
			const FVector P = ToBlender(Hit.ImpactPoint);
			const FVector N(Hit.ImpactNormal.X, -Hit.ImpactNormal.Y, Hit.ImpactNormal.Z);
			Out.Add(FString::Printf(TEXT("%s hit %.3f %.3f %.3f normal %.3f %.3f %.3f dist %.2f %s"), *F[0], P.X, P.Y, P.Z, N.X, N.Y, N.Z, Hit.Distance / 100.0,
				Hit.GetActor() ? *Hit.GetActor()->GetActorNameOrLabel() : TEXT("-")));
		}
		else
		{
			Out.Add(FString::Printf(TEXT("%s miss"), *F[0]));
		}
	}
	FFileHelper::SaveStringArrayToFile(Out, *(Dir / FString::Printf(TEXT("probe_%s.txt"), *StateName().ToString())));
	Say(FString::Printf(TEXT("probe %s: %d rays"), *StateName().ToString(), Out.Num()));
}

bool AColosseumWalkTests::TickSwitch(float DeltaSeconds)
{
	AColosseumVisitor* V = Visitor();
	UCharacterMovementComponent* Move = V->GetCharacterMovement();
	const FName S = StateName();
	if (Item < 0)
	{
		Item = 0;
		SubStep = 0;
	}
	while (Item < V->Viewpoints.Num() && V->Viewpoints[Item].State != S)
	{
		++Item;
	}
	if (Item >= V->Viewpoints.Num())
	{
		return true;
	}
	ItemTime += DeltaSeconds;
	switch (SubStep)
	{
	case 0:
		if ((S == AColosseumVisitor::Past) != Time->IsPast())
		{
			V->RequestWorldState(S);
			return false;
		}
		if (!V->IsWorldReady())
		{
			return false;
		}
		V->GoTo(Item);
		ItemTime = 0.0f;
		Rest.Reset();
		SubStep = 1;
		break;
	case 1:
		// at most 1.5 s, less once the visitor is at rest (only with -MonumentsFastWaits)
		if (ItemTime < 1.5f && !Rest.Update(V, DeltaSeconds))
		{
			break;
		}
		Before = V->GetActorLocation();
		ItemInfo = FString::Printf(TEXT("%s, %s"), Move->IsMovingOnGround() ? TEXT("standing") : V->IsFlying() ? TEXT("flying") : TEXT("falling"),
			*ToBlender(Before).ToString());
		Time->Switch();
		SubStep = 2;
		break;
	case 2:
		if (Time->IsSwitching() || !Time->IsReady())
		{
			break;
		}
		FixedAt = V->GetActorLocation();
		ItemTime = 0.0f;
		Rest.Reset();
		SubStep = 3;
		break;
	case 3:
		if (ItemTime < 1.5f && !Rest.Update(V, DeltaSeconds))
		{
			break;
		}
		{
			const bool bFits = V->MakeProbe().Fits(V->GetActorLocation());
			const bool bStand = Move->IsMovingOnGround(), bFly = V->IsFlying();
			const float Drift = (V->GetActorLocation() - FixedAt).Size() / 100.0f;
			const bool bOk = bFits && (bStand || bFly) && Drift < 0.5f;
			(bOk ? Passed : Failed)++;
			Say(FString::Printf(TEXT("%s switch at %-14s from %s (%s): now %s at %s, moved %.2f m by the switch, %.2f m since%s"), bOk ? TEXT("PASS") : TEXT("FAIL"),
				*V->Viewpoints[Item].Name, *S.ToString(), *ItemInfo, bStand ? TEXT("standing") : bFly ? TEXT("flying") : TEXT("FALLING"),
				*ToBlender(V->GetActorLocation()).ToString(), (FixedAt - Before).Size() / 100.0f, Drift, bFits ? TEXT("") : TEXT(", IN THE MASONRY")));
		}
		++Item;
		SubStep = 0;
		break;
	default:
		break;
	}
	return false;
}

bool AColosseumWalkTests::TickRandom(float DeltaSeconds)
{
	AColosseumVisitor* V = Visitor();
	UCharacterMovementComponent* Move = V->GetCharacterMovement();
	const FName S = StateName();
	const float HH = V->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	if (Item < 0)
	{
		// places in and near the building, drawn with a fixed seed
		int32 Count = 100;
		FParse::Value(FCommandLine::Get(), TEXT("ColosseumWalkRandom="), Count);
		const Monuments::FReachResult& R = Reach[StateIndex];
		TArray<int32> Near;
		for (int32 i = 0; i < R.Feet.Num(); ++i)
		{
			if (OuterFactor(ToBlender(R.Feet[i])) < 1.2)
			{
				Near.Add(i);
			}
		}
		FRandomStream Rng(1979 + StateIndex);
		Spots.Reset();
		for (int32 k = 0; k < Count && Near.Num() > 0; ++k)
		{
			Spots.Add(R.Feet[Near[Rng.RandRange(0, Near.Num() - 1)]]);
		}
		Say(FString::Printf(TEXT("random places in %s: %d of %d near the building"), *S.ToString(), Spots.Num(), Near.Num()));
		Item = 0;
		SubStep = 0;
	}
	if (Item >= Spots.Num())
	{
		return true;
	}
	ItemTime += DeltaSeconds;
	switch (SubStep)
	{
	case 0:
		if ((S == AColosseumVisitor::Past) != Time->IsPast())
		{
			V->RequestWorldState(S);
			return false;
		}
		if (!V->IsWorldReady())
		{
			return false;
		}
		Move->SetMovementMode(MOVE_Falling);
		Move->StopMovementImmediately();
		V->SetActorLocation(Spots[Item] + FVector(0.0, 0.0, HH + 2.0), false, nullptr, ETeleportType::TeleportPhysics);
		if (V->GetController())
		{
			V->GetController()->SetControlRotation(FRotator(0.0, 360.0 * FMath::Frac(Item * 0.618034), 0.0));
		}
		ItemTime = 0.0f;
		Rest.Reset();
		SubStep = 1;
		break;
	case 1:
		// at most 0.6 s to land, less once at rest
		if (ItemTime < 0.6f && !Rest.Update(V, DeltaSeconds))
		{
			break;
		}
		{
			Before = V->GetActorLocation();
			ItemInfo = Move->IsMovingOnGround() ? TEXT("standing") : TEXT("NOT STANDING BEFORE");
			// the switch's own rule, at once (the dissolve only hides it): the other state, then onto free floor
			Time->SetPast(!Time->IsPast());
			GetWorld()->FlushLevelStreaming(EFlushLevelStreamingType::Visibility);
			const Monuments::EStand Stand = V->StandOnFreeFloor();
			ItemInfo += FString::Printf(TEXT(", %s"), Monuments::StandName(Stand));
			FixedAt = V->GetActorLocation();
		}
		ItemTime = 0.0f;
		Rest.Reset();
		SubStep = 2;
		break;
	case 2:
		if (ItemTime < 1.5f && !Rest.Update(V, DeltaSeconds))
		{
			break;
		}
		{
			const bool bFits = V->MakeProbe().Fits(V->GetActorLocation());
			const bool bStand = Move->IsMovingOnGround(), bFly = V->IsFlying();
			const float Drift = (V->GetActorLocation() - FixedAt).Size() / 100.0f;
			ItemInfo += FString::Printf(TEXT(", then %s, %.2f m since%s"), bStand ? TEXT("standing") : bFly ? TEXT("flying") : TEXT("FALLING"), Drift,
				bFits ? TEXT("") : TEXT(", IN THE MASONRY"));
			// fails now if falling or in a wall; the moves come next
			SubStep = (bFits && (bStand || bFly) && Drift < 0.5f) ? 3 : 5;
			Before = V->GetActorLocation();
			MaxMove = 0.0f;
			ItemTime = 0.0f;
		}
		break;
	case 3:
	{
		// push four ways in turn, 0.4 s each: stuck if it moves nowhere (it has moved once past 25 cm, so the
		// pushing ends there with -MonumentsFastWaits; without it: all four ways)
		const int32 Way = FMath::FloorToInt(ItemTime / 0.4f);
		if (Way < 4 && (MaxMove <= 25.0f || !Monuments::FastTestWaits()))
		{
			const FRotator Yaw(0.0, 90.0 * Way, 0.0);
			V->AddMovementInput(Yaw.Vector(), 1.0f);
			MaxMove = FMath::Max(MaxMove, static_cast<float>(FVector::Dist2D(V->GetActorLocation(), Before)));
			break;
		}
		SubStep = 4;
		break;
	}
	case 4:
	case 5:
	{
		const bool bOk = SubStep == 4 && MaxMove > 25.0f;
		(bOk ? Passed : Failed)++;
		Say(FString::Printf(TEXT("%s random %3d in %s at %s: %s%s"), bOk ? TEXT("PASS") : TEXT("FAIL"), Item, *S.ToString(), *ToBlender(Spots[Item]).ToString(),
			*ItemInfo, SubStep == 4 ? *FString::Printf(TEXT(", moves %.2f m%s"), MaxMove / 100.0f, MaxMove > 25.0f ? TEXT("") : TEXT(" STUCK")) : TEXT("")));
		++Item;
		SubStep = 0;
		break;
	}
	default:
		break;
	}
	return false;
}
