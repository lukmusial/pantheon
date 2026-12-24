#include "ColosseumWalkTests.h"

#include "ColosseumArena.h"
#include "ColosseumTime.h"
#include "ColosseumVisitor.h"
#include "Components/CapsuleComponent.h"
#include "Components/PoseableMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "GhostGladiator.h"
#include "HAL/FileManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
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
		Phase = StateIndex == 0 && Tests.Contains(TEXT("hide")) ? EPhase::Hide : EPhase::Reach;
		break;
	case EPhase::Hide:
		if (TickHide())
		{
			Phase = EPhase::Reach;
		}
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
			Phase = EPhase::Route;
			Item = -1;
		}
		break;
	case EPhase::Route:
		if (!Tests.Contains(TEXT("route")) || TickRoute(DeltaSeconds))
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
			if (Tests.Contains(TEXT("route")))
			{
				Say(FString::Printf(TEXT("routes: %d pass, %d fail"), RoutePassed, RouteFailed));
			}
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
	// the building, the piazza round it, the fountain, the Colossus, the Arch of Constantine and the Temple of Venus and
	// Roma (its platform reaches x -297)
	O.Bounds = FBox(FromBlender(FVector(-305.0, 120.0, -50.0)), FromBlender(FVector(200.0, -120.0, 200.0)));
	O.Bounds = FBox(O.Bounds.Min.ComponentMin(O.Bounds.Max), O.Bounds.Min.ComponentMax(O.Bounds.Max));
	// from the start: the first viewpoint of this state
	V->GoTo(FMath::Max(V->FindViewpoint(V->Viewpoints[0].Name), 0));
	O.Starts.Add(V->GetActorLocation() - FVector(0.0, 0.0, HH));
	LoadRoutes();
	for (const FWalkTarget& St : Starts)
	{
		if (St.State == StateName())
		{
			O.Starts.Add(FromBlender(St.Feet));
			Say(FString::Printf(TEXT("reach: also from %s (%.2f, %.2f, %.2f)"), *St.Name, St.Feet.X, St.Feet.Y, St.Feet.Z));
		}
	}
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
	LoadRoutes();
	int32 TargetsOk = 0, TargetsCount = 0;
	for (const FWalkTarget& T : Targets)
	{
		if (T.State != StateName())
		{
			continue;
		}
		++TargetsCount;
		const int32 N = Out.Nearest(FromBlender(T.Feet), 75.0f, 60.0f);
		TargetsOk += N >= 0 ? 1 : 0;
		Say(FString::Printf(TEXT("  target %-22s %s"), *T.Name, N >= 0 ? *FString::Printf(TEXT("reached (%.2f, %.2f, %.2f)"), ToBlender(Out.Feet[N]).X,
			ToBlender(Out.Feet[N]).Y, ToBlender(Out.Feet[N]).Z) : TEXT("NOT REACHED")));
	}
	if (TargetsCount)
	{
		Say(FString::Printf(TEXT("  targets of %s reached: %d of %d"), *StateName().ToString(), TargetsOk, TargetsCount));
	}
}

void AColosseumWalkTests::LoadRoutes()
{
	if (bRoutesLoaded)
	{
		return;
	}
	bRoutesLoaded = true;
	// target <past|ruin> <name> x y z            a place the reach flood must get to (feet, Blender metres)
	// route  <past|ruin> <name> x y z x y z ...  points to walk through in turn with the character movement (feet)
	// start  <past|ruin> <name> x y z            another place the reach flood starts from: a place a route walks to
	//                                            but the flood's grid cannot climb to (a narrow flight diagonal to it),
	//                                            so the random and leak tests cover what lies beyond
	FString File = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("../../tools/walk_routes.txt"));
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumWalkRoutes="), File);
	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *File))
	{
		Say(FString::Printf(TEXT("routes: cannot read %s"), *File));
		return;
	}
	for (const FString& Raw : Lines)
	{
		TArray<FString> F;
		Raw.TrimStartAndEnd().ParseIntoArrayWS(F);
		if (F.Num() < 6 || F[0].StartsWith(TEXT("#")))
		{
			continue;
		}
		const FName State = F[1] == TEXT("ruin") ? AColosseumVisitor::Ruin : AColosseumVisitor::Past;
		if (F[0] == TEXT("target"))
		{
			Targets.Add({F[2], State, FVector(FCString::Atod(*F[3]), FCString::Atod(*F[4]), FCString::Atod(*F[5]))});
		}
		else if (F[0] == TEXT("start"))
		{
			Starts.Add({F[2], State, FVector(FCString::Atod(*F[3]), FCString::Atod(*F[4]), FCString::Atod(*F[5]))});
		}
		else if (F[0] == TEXT("route") && F.Num() >= 9 && (F.Num() - 3) % 3 == 0)
		{
			FWalkRoute R{F[2], State, {}};
			for (int32 i = 3; i + 2 < F.Num(); i += 3)
			{
				R.Points.Add(FVector(FCString::Atod(*F[i]), FCString::Atod(*F[i + 1]), FCString::Atod(*F[i + 2])));
			}
			Routes.Add(R);
		}
	}
	Say(FString::Printf(TEXT("routes: %d routes, %d targets, %d more flood starts from %s"), Routes.Num(), Targets.Num(), Starts.Num(), *File));
}

bool AColosseumWalkTests::TickRoute(float DeltaSeconds)
{
	AColosseumVisitor* V = Visitor();
	UCharacterMovementComponent* Move = V->GetCharacterMovement();
	const FName S = StateName();
	const float HH = V->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	if (Item < 0)
	{
		LoadRoutes();
		Item = 0;
		SubStep = 0;
	}
	while (Item < Routes.Num() && Routes[Item].State != S)
	{
		++Item;
	}
	if (Item >= Routes.Num())
	{
		return true;
	}
	const FWalkRoute& R = Routes[Item];
	ItemTime += DeltaSeconds;
	auto Finish = [&](bool bOk, const FString& Why)
	{
		(bOk ? RoutePassed : RouteFailed)++;
		const FVector Feet = ToBlender(V->GetActorLocation() - FVector(0.0, 0.0, HH));
		Say(FString::Printf(TEXT("%s route %-22s in %s: %s, %d of %d points, at (%.2f, %.2f, %.2f) after %.1f s%s"), bOk ? TEXT("PASS") : TEXT("FAIL"), *R.Name,
			*S.ToString(), bOk ? TEXT("walked") : TEXT("STOPPED"), Waypoint, R.Points.Num(), Feet.X, Feet.Y, Feet.Z, ItemTime, *Why));
		++Item;
		SubStep = 0;
	};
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
		V->SetActorLocation(FromBlender(R.Points[0]) + FVector(0.0, 0.0, HH + 2.0), false, nullptr, ETeleportType::TeleportPhysics);
		ItemTime = 0.0f;
		Rest.Reset();
		Waypoint = 1;
		BestDist = TNumericLimits<float>::Max();
		SinceBest = 0.0f;
		SubStep = 1;
		break;
	case 1:
		if (ItemTime < 1.0f && !Rest.Update(V, DeltaSeconds))
		{
			break;
		}
		ItemTime = 0.0f;
		SubStep = 2;
		break;
	case 2:
	{
		const FVector Feet = V->GetActorLocation() - FVector(0.0, 0.0, HH);
		const FVector Goal = FromBlender(R.Points[Waypoint]);
		const float Dist = FVector::Dist2D(Feet, Goal);
		if (Dist < 40.0f && FMath::Abs(Feet.Z - Goal.Z) < 100.0f)
		{
			if (++Waypoint >= R.Points.Num())
			{
				Finish(true, TEXT(""));
				break;
			}
			BestDist = TNumericLimits<float>::Max();
			SinceBest = 0.0f;
			break;
		}
		if (Dist < BestDist - 5.0f)
		{
			BestDist = Dist;
			SinceBest = 0.0f;
		}
		else if ((SinceBest += DeltaSeconds) > 3.0f || ItemTime > 240.0f)
		{
			// what stops it: the floor it stands on, and what a sweep of its capsule 30 cm on meets at its own height
			// and 45 cm up (the step-up height)
			const FVector Ahead = FVector(Goal.X - Feet.X, Goal.Y - Feet.Y, 0.0).GetSafeNormal() * 30.0f;
			const UCapsuleComponent* Cap = V->GetCapsuleComponent();
			FCollisionQueryParams Q(SCENE_QUERY_STAT(RouteBlock), true, V);
			FString Blocks;
			auto Named = [](const FHitResult& H) -> FString
			{
				const UStaticMeshComponent* C = Cast<UStaticMeshComponent>(H.GetComponent());
				return C && C->GetStaticMesh() ? C->GetStaticMesh()->GetName() : H.GetComponent() ? H.GetComponent()->GetName() : FString(TEXT("none"));
			};
			for (const float Up : {0.0f, 45.0f})
			{
				FHitResult H;
				const FVector From = V->GetActorLocation() + FVector(0.0, 0.0, Up);
				if (GetWorld()->SweepSingleByChannel(H, From, From + Ahead, FQuat::Identity, ECC_Pawn,
						FCollisionShape::MakeCapsule(Cap->GetScaledCapsuleRadius(), Cap->GetScaledCapsuleHalfHeight()), Q))
				{
					Blocks += FString::Printf(TEXT("; +%.0f cm: %s at z %.2f, normal z %.2f%s"), Up, *Named(H),
						ToBlender(H.ImpactPoint).Z, H.ImpactNormal.Z, H.bStartPenetrating ? TEXT(" (inside)") : TEXT(""));
				}
				else
				{
					Blocks += FString::Printf(TEXT("; +%.0f cm: clear"), Up);
				}
			}
			const FFindFloorResult& Fl = Move->CurrentFloor;
			Finish(false, FString::Printf(TEXT(", %.2f m short of point %d (%.2f, %.2f, %.2f)%s; floor %s %s, %.1f cm below, normal z %.2f%s"), Dist / 100.0f,
				Waypoint, R.Points[Waypoint].X, R.Points[Waypoint].Y, R.Points[Waypoint].Z, Move->IsMovingOnGround() ? TEXT("") : TEXT(", NOT ON THE GROUND"),
				*Named(Fl.HitResult), Fl.IsWalkableFloor() ? TEXT("walkable") : TEXT("not walkable"),
				Fl.FloorDist, Fl.HitResult.ImpactNormal.Z, *Blocks));
			break;
		}
		const FVector Heading = FVector(Goal.X - Feet.X, Goal.Y - Feet.Y, 0.0).GetSafeNormal();
		if (V->GetController())
		{
			V->GetController()->SetControlRotation(Heading.Rotation());
		}
		V->AddMovementInput(Heading, 1.0f);
		break;
	}
	default:
		break;
	}
	return false;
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

bool AColosseumWalkTests::TickHide()
{
	AColosseumArena* Arena = Time->GetArena();
	if (!Arena)
	{
		return false;
	}
	static const float Until = [] { float V = 150.0f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumHideClock="), V); return V; }();
	const float Clock = Arena->GetClock();
	// the bodies as drawn in the last frame: how much each bone's step of a tick differs from its step before
	// (a hand struck, or taking a new grip, changes its step by up to 52 cm in the fights never hidden, and that can fall in
	// the ticks after a hide as in any other)
	constexpr float QuickestMove = 55.0f;
	static const FName Bones[] = {TEXT("pelvis"), TEXT("spine_05"), TEXT("head"), TEXT("hand_l"), TEXT("hand_r"), TEXT("calf_l"), TEXT("calf_r"),
		TEXT("foot_l"), TEXT("foot_r")};
	float Moved = 0.0f, Jolt = 0.0f;
	int32 Figure = 0, JoltFigure = -1;
	FName JoltBone;
	for (TActorIterator<AGhostGladiator> It(GetWorld()); It; ++It, ++Figure)
	{
		const UPoseableMeshComponent* Mesh = It->FindComponentByClass<UPoseableMeshComponent>();
		if (!Mesh)
		{
			continue;
		}
		FGhostSample& G = Ghosts.FindOrAdd(Figure);
		const bool bFirst = G.Last.IsEmpty();
		G.Last.SetNumZeroed(UE_ARRAY_COUNT(Bones));
		G.Step.SetNumZeroed(UE_ARRAY_COUNT(Bones));
		TArray<FVector, TInlineAllocator<16>> At;
		for (const FName& Bone : Bones)
		{
			At.Add(const_cast<UPoseableMeshComponent*>(Mesh)->GetBoneLocationByName(Bone, EBoneSpaces::WorldSpace));
			BadBones += At.Last().ContainsNaN() || At.Last().Z < -100.0 || At.Last().Z > 400.0 ? 1 : 0;
		}
		for (int32 i = 0; i < At.Num(); ++i)
		{
			const FVector Step = At[i] - G.Last[i];
			if (!bFirst)
			{
				Moved = FMath::Max(Moved, static_cast<float>(Step.Size()));
				const float J = static_cast<float>((Step - G.Step[i]).Size());
				if (J > Jolt)
				{
					Jolt = J;
					JoltFigure = Figure;
					JoltBone = Bones[i];
				}
			}
			if (!bFirst && !Arena->IsPaused() && HiddenFrames == 0)
			{
				G.Step[i] = Step;      // (kept while hidden, for the first step after)
			}
			G.Last[i] = At[i];
		}
	}
	if (Arena->IsPaused())
	{
		// (the first hidden frame still shows the last step before it)
		if (++HiddenFrames > 1)
		{
			WorstHidden = FMath::Max(WorstHidden, Moved);
			ClockHidden = FMath::Max(ClockHidden, Clock - HideClock);
		}
		ShownFrames = 0;
	}
	else
	{
		HiddenFrames = 0;
		if (++ShownFrames <= 6 && HideCount > 0)
		{
			if (Jolt > WorstShown)
			{
				WorstShown = Jolt;
				Say(FString::Printf(TEXT("hide %d: at clock %.2f, %d frames after, figure %d %s: step changed by %.1f cm"), HideCount, Clock, ShownFrames,
					JoltFigure, *JoltBone.ToString(), Jolt));
			}
		}
		else if (HideClock > 1.0f)
		{
			WorstPlain = FMath::Max(WorstPlain, Jolt);
		}
	}
	if (HideClock < 0.0f)
	{
		HideNext = Clock + 0.2f;      // (the bones' steps are known from the second tick on)
	}
	HideClock = Clock;
	if (HideKind < 0)
	{
		if (Clock < HideNext || !Time->IsReady() || Time->IsSwitching())
		{
			return false;
		}
		if (Clock >= Until)
		{
			Say(FString::Printf(TEXT("%s hide: %d times (%d in the salute, %d in the fights); step change at most %.1f cm shown again, %.1f cm otherwise; hidden: moved %.3f cm, clock %.4f s; %d bad bones"),
				WorstShown <= FMath::Max(WorstPlain, QuickestMove) && WorstHidden < 0.01f && ClockHidden <= 0.0f && BadBones == 0 && HideCount > 0 ? TEXT("PASS") : TEXT("FAIL"), HideCount, HideSalute, HideFight, WorstShown, WorstPlain, WorstHidden, ClockHidden, BadBones));
			return true;
		}
		HideKind = HideRand.RandRange(0, 9);
		HideKind = HideKind < 3 ? 0 : HideKind < 6 ? 1 : HideKind < 8 ? 2 : 3;
		++HideCount;
		(Arena->IsSaluting() ? HideSalute : HideFight)++;
		HidePresses = 0;
		HideFrames = 0;
		UE_LOG(LogMonuments, Display, TEXT("[walk] hide %d kind %d at clock %.3f%s"), HideCount, HideKind, Clock, Arena->IsSaluting() ? TEXT(" (salute)") : TEXT(""));
	}
	if (HideFrames-- > 0)
	{
		return false;
	}
	bool bDone = false;
	switch (HideKind)
	{
	case 0:      // the state, there and back
	case 1:      // the ghosts, off and on
		if (HidePresses == 0)
		{
			HideKind == 0 ? Time->SetPast(false) : Time->SetGhosts(false);
			HideFrames = HideRand.RandRange(0, 90);
		}
		else
		{
			HideKind == 0 ? Time->SetPast(true) : Time->SetGhosts(true);
			bDone = true;
		}
		break;
	case 2:      // both, over and over: several in one frame, then one a frame
		for (int32 k = 0; k < 4; ++k)
		{
			Time->SetGhosts(k % 2 != 0);
		}
		Time->SetPast(HidePresses % 2 != 0);
		bDone = HidePresses >= 11;
		break;
	default:     // the real switch, T pressed again and again; then back
		if (HidePresses < 40 || Time->IsSwitching() || !Time->IsReady())
		{
			if (HidePresses < 40 || HidePresses % 7 == 0)
			{
				Time->Switch();
			}
			bDone = HidePresses > 3000;
		}
		else if (!Time->IsPast())
		{
			Time->Switch();
		}
		else
		{
			bDone = true;
		}
		break;
	}
	++HidePresses;
	if (bDone)
	{
		HideKind = -1;
		HideNext = Clock + (Arena->IsSaluting() ? HideRand.FRandRange(0.15f, 1.0f) : HideRand.FRandRange(0.2f, 5.0f));
	}
	return false;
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
