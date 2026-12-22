#include "MonumentsReach.h"

#include "Async/ParallelFor.h"
#include "CollisionQueryParams.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "Misc/FileHelper.h"
#include "Monuments.h"
#include "MonumentsFloor.h"

namespace Monuments
{
	namespace
	{
		constexpr float LevelHeight = 90.0f;   // places in one column closer than this are the same place

		FIntVector KeyOf(const FVector& Feet, float Spacing)
		{
			return FIntVector(FMath::RoundToInt(Feet.X / Spacing), FMath::RoundToInt(Feet.Y / Spacing), FMath::RoundToInt(Feet.Z / LevelHeight));
		}

	}

	bool ReachStep(const FCapsuleProbe& Probe, const FVector& Feet, const FVector2D& Target, float StepUp, float MaxDrop, FVector& Out, FString* Why)
	{
		auto No = [Why](const TCHAR* S) { if (Why) { *Why = S; } return false; };
		{
			const float Lift = Probe.HalfHeight + 2.0f;
			const FVector C = Feet + FVector(0.0, 0.0, Lift);
			const FVector Across(Target.X, Target.Y, C.Z);
			FVector Stand;
			float FloorZ = 0.0f;
			const bool bClear = Probe.Clear(C, Across);
			if (bClear)
			{
				if (Probe.FloorBelow(Across, MaxDrop + 2.0f, Stand, &FloorZ))
				{
					Out = FVector(Target.X, Target.Y, FloorZ);
					return true;
				}
				// no floor from just above the feet: on a stair the feet can be a few cm below the next tread (the
				// capsule perched on a riser's edge sinks below its top), so the sweep starts inside that tread. Try the
				// step-up below before giving up (it only finds floor within StepUp, so a real ledge still stops here)
			}
			// blocked: step up onto it, as the character movement does: as far up as the ceiling lets it, at most StepUp
			FVector Up = C + FVector(0.0, 0.0, StepUp);
			{
				FHitResult Hit;
				const FCollisionShape Shape = FCollisionShape::MakeCapsule(Probe.Radius - 1.0f, Probe.HalfHeight - 1.0f);
				if (Probe.World->SweepSingleByChannel(Hit, C, Up, FQuat::Identity, ECC_Pawn, Shape, Probe.Params))
				{
					if (Hit.bStartPenetrating)
					{
						return No(TEXT("in the masonry"));
					}
					Up = Hit.Location - FVector(0.0, 0.0, 0.5);
				}
			}
			const float Lifted = Up.Z - C.Z;
			if (Lifted <= 1.0f)
			{
				return No(bClear ? TEXT("across clear, no floor (ledge or steep)") : TEXT("blocked, no room to step up"));
			}
			// under a low or sloping ceiling the full lift can be blocked across where a smaller one (just over the
			// step) passes: try a few
			bool bAcross = false;
			for (const float F : {1.0f, 0.75f, 0.5f, 0.3f})
			{
				const float L = Lifted * F;
				const FVector From(C.X, C.Y, C.Z + L);
				const FVector UpAcross(Target.X, Target.Y, From.Z);
				if (!Probe.Clear(From, UpAcross))
				{
					continue;
				}
				bAcross = true;
				if (Probe.FloorBelow(UpAcross, L + 4.0f, Stand, &FloorZ) && FloorZ <= Feet.Z + StepUp + 1.0f)
				{
					Out = FVector(Target.X, Target.Y, FloorZ);
					return true;
				}
			}
			if (!bAcross)
			{
				return No(bClear ? TEXT("across clear, no floor (ledge or steep)") : *FString::Printf(TEXT("blocked, and blocked %.0f cm up"), Lifted));
			}
			return No(bClear ? TEXT("across clear, no floor (ledge or steep)") : TEXT("stepped up and across, no floor within the step"));
		}
	}

	namespace
	{
		bool StepTo(const FCapsuleProbe& Probe, const FVector& Feet, const FVector2D& Target, float StepUp, float MaxDrop, FVector& Out)
		{
			return ReachStep(Probe, Feet, Target, StepUp, MaxDrop, Out);
		}
	}

	void FReachResult::Index() const
	{
		if (Columns.Num() == Feet.Num())
		{
			return;
		}
		Columns.Reset();
		for (int32 i = 0; i < Feet.Num(); ++i)
		{
			Columns.Add(FIntPoint(FMath::RoundToInt(Feet[i].X / Spacing), FMath::RoundToInt(Feet[i].Y / Spacing)), i);
		}
	}

	int32 FReachResult::Nearest(const FVector& InFeet, float MaxSide, float MaxUp) const
	{
		Index();
		const int32 R = FMath::CeilToInt(MaxSide / Spacing);
		const FIntPoint C(FMath::RoundToInt(InFeet.X / Spacing), FMath::RoundToInt(InFeet.Y / Spacing));
		int32 Best = -1;
		double BestD = TNumericLimits<double>::Max();
		TArray<int32> Here;
		for (int32 dx = -R; dx <= R; ++dx)
		{
			for (int32 dy = -R; dy <= R; ++dy)
			{
				Here.Reset();
				Columns.MultiFind(FIntPoint(C.X + dx, C.Y + dy), Here);
				for (const int32 i : Here)
				{
					const FVector D = Feet[i] - InFeet;
					if (FMath::Abs(D.Z) <= MaxUp && D.Size2D() <= MaxSide && D.SizeSquared() < BestD)
					{
						BestD = D.SizeSquared();
						Best = i;
					}
				}
			}
		}
		return Best;
	}

	TArray<FVector> FReachResult::PathTo(int32 Node) const
	{
		TArray<FVector> Path;
		for (int32 i = Node; i >= 0 && Path.Num() < 100000; i = Parent[i])
		{
			Path.Insert(Feet[i], 0);
		}
		return Path;
	}

	bool FReachResult::Save(const FString& File) const
	{
		TArray<FString> Lines;
		Lines.Reserve(Feet.Num() + 1);
		Lines.Add(TEXT("x,y,z"));
		for (const FVector& F : Feet)
		{
			const FVector B = ToBlender(F);
			Lines.Add(FString::Printf(TEXT("%.2f,%.2f,%.2f"), B.X, B.Y, B.Z));
		}
		return FFileHelper::SaveStringArrayToFile(Lines, *File);
	}

	void RunReach(UWorld* World, float CapsuleRadius, float CapsuleHalfHeight, const FReachOptions& Options, FReachResult& Out)
	{
		const double T0 = FPlatformTime::Seconds();
		const FCapsuleProbe Probe(World, CapsuleRadius, CapsuleHalfHeight, Options.Ignore);
		Out = FReachResult();
		Out.Spacing = Options.Spacing;
		TMap<FIntVector, int32> Seen;
		for (const FVector& S : Options.Starts)
		{
			FVector Stand;
			float FloorZ = 0.0f;
			if (Probe.FloorBelow(S + FVector(0.0, 0.0, CapsuleHalfHeight + 30.0f), 200.0f, Stand, &FloorZ))
			{
				const FVector F(S.X, S.Y, FloorZ);
				if (!Seen.Contains(KeyOf(F, Options.Spacing)))
				{
					Seen.Add(KeyOf(F, Options.Spacing), Out.Feet.Num());
					Out.Feet.Add(F);
					Out.Parent.Add(-1);
				}
			}
			else
			{
				UE_LOG(LogMonuments, Warning, TEXT("[reach] no floor under the start %s"), *ToBlender(S).ToString());
			}
		}
		const FVector2D Dirs[4] = {FVector2D(1, 0), FVector2D(-1, 0), FVector2D(0, 1), FVector2D(0, -1)};
		const bool bParallel = Options.Threads != 1;
		int32 Head = 0;
		struct FTry
		{
			bool bOk = false;
			FVector Feet;
		};
		TArray<FTry> Tries;
		while (Head < Out.Feet.Num() && Out.Feet.Num() < Options.NodeLimit)
		{
			// one wave of the flood at a time: the moves out of every place in it are tried in parallel, then added
			const int32 WaveEnd = Out.Feet.Num();
			const int32 Count = WaveEnd - Head;
			Tries.SetNum(Count * 4, EAllowShrinking::No);
			const int32 Base = Head;
			auto Work = [&](int32 j)
			{
				const FVector From = Out.Feet[Base + j / 4];
				const FVector2D D = Dirs[j % 4] * Options.Spacing;
				const FVector2D Goal = FVector2D(From) + D;
				FTry& T = Tries[j];
				T.bOk = false;
				if (!Options.Bounds.IsInsideXY(FVector(Goal.X, Goal.Y, 0.0)))
				{
					return;
				}
				// in two halves, so that stairs climb one or two treads at a time
				FVector Mid;
				if (StepTo(Probe, From, FVector2D(From) + 0.5f * D, Options.StepUp, Options.MaxDrop, Mid))
				{
					T.bOk = StepTo(Probe, Mid, Goal, Options.StepUp, Options.MaxDrop, T.Feet);
				}
			};
			if (bParallel)
			{
				ParallelFor(Count * 4, Work);
			}
			else
			{
				for (int32 j = 0; j < Count * 4; ++j)
				{
					Work(j);
				}
			}
			for (int32 j = 0; j < Count * 4; ++j)
			{
				if (!Tries[j].bOk)
				{
					continue;
				}
				const FIntVector K = KeyOf(Tries[j].Feet, Options.Spacing);
				if (Seen.Contains(K))
				{
					continue;
				}
				Seen.Add(K, Out.Feet.Num());
				Out.Feet.Add(Tries[j].Feet);
				Out.Parent.Add(Base + j / 4);
			}
			Head = WaveEnd;
		}
		Out.bLimit = Out.Feet.Num() >= Options.NodeLimit;
		Out.Seconds = FPlatformTime::Seconds() - T0;
		UE_LOG(LogMonuments, Display, TEXT("[reach] %d places in %.0f s%s"), Out.Feet.Num(), Out.Seconds, Out.bLimit ? TEXT(" (limit)") : TEXT(""));
	}
}
