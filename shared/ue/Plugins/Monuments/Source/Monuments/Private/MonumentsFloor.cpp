#include "MonumentsFloor.h"

#include "Engine/World.h"
#include "MonumentsReach.h"

namespace Monuments
{
	const TCHAR* StandName(EStand S)
	{
		return S == EStand::Free ? TEXT("free") : S == EStand::Moved ? TEXT("moved") : TEXT("fly");
	}

	FCapsuleProbe::FCapsuleProbe(UWorld* InWorld, float InRadius, float InHalfHeight, const AActor* Ignore)
		: World(InWorld), Radius(InRadius), HalfHeight(InHalfHeight), Params(TEXT("MonumentsFloor"), true)
	{
		if (Ignore)
		{
			Params.AddIgnoredActor(Ignore);
		}
	}

	bool FCapsuleProbe::Fits(const FVector& P) const
	{
		// a hair smaller than the capsule, so that resting on the floor or touching a wall does not count
		const FCollisionShape Shape = FCollisionShape::MakeCapsule(Radius - 1.0f, HalfHeight - 1.0f);
		return !World->OverlapAnyTestByChannel(P, FQuat::Identity, ECC_Pawn, Shape, Params);
	}

	bool FCapsuleProbe::Clear(const FVector& A, const FVector& B) const
	{
		const FCollisionShape Shape = FCollisionShape::MakeCapsule(Radius - 1.0f, HalfHeight - 1.0f);
		return !World->SweepTestByChannel(A, B, FQuat::Identity, ECC_Pawn, Shape, Params);
	}

	bool FCapsuleProbe::FloorBelow(const FVector& P, float Drop, FVector& OutCentre, float* OutFloorZ) const
	{
		const FCollisionShape Shape = FCollisionShape::MakeCapsule(Radius - 0.5f, HalfHeight);
		FHitResult Hit;
		if (!World->SweepSingleByChannel(Hit, P, P - FVector(0.0, 0.0, Drop), FQuat::Identity, ECC_Pawn, Shape, Params))
		{
			return false;
		}
		if (Hit.bStartPenetrating || Hit.ImpactNormal.Z < WalkableZ)
		{
			// a steep or edge contact: the floor may still be right under the middle
			if (Hit.bStartPenetrating)
			{
				return false;
			}
			FHitResult Ray;
			const FVector Foot = Hit.Location - FVector(0.0, 0.0, HalfHeight - 2.0);
			// as deep as the character movement still perches on an edge (its step-up height, 45 cm): with 30 cm the
			// flood stopped on the 29 cm risers of the ruined Temple of Venus and Roma's east stair, which the visitor walks
			if (!World->LineTraceSingleByChannel(Ray, Foot, Foot - FVector(0.0, 0.0, 47.0), ECC_Pawn, Params) || Ray.ImpactNormal.Z < WalkableZ)
			{
				return false;
			}
		}
		OutCentre = Hit.Location + FVector(0.0, 0.0, 2.0);
		if (OutFloorZ)
		{
			*OutFloorZ = Hit.Location.Z - HalfHeight;
		}
		return Fits(OutCentre);
	}

	EStand FindFreeFloor(const FCapsuleProbe& Probe, const FVector& Centre, bool bFlying, FVector& OutCentre, float MaxDrop, float MaxSide, float MaxRise)
	{
		OutCentre = Centre;
		const bool bFits = Probe.Fits(Centre);
		FVector Stand;
		// a place to stand must let the visitor walk away from it: two steps of the reach flood in one of eight
		// directions (a capsule can fit on a plinth or in a niche it cannot leave; random spot 2 of the walk test)
		auto Mobile = [&Probe](const FVector& C)
		{
			const FVector Feet = C - FVector(0.0, 0.0, Probe.HalfHeight + 2.0f);
			for (int32 k = 0; k < 8; ++k)
			{
				const FVector2D Dir(FMath::Cos(k * PI / 4.0f), FMath::Sin(k * PI / 4.0f));
				FVector A, B;
				if (ReachStep(Probe, Feet, FVector2D(Feet) + Dir * 25.0f, 45.0f, 150.0f, A) && ReachStep(Probe, A, FVector2D(Feet) + Dir * 50.0f, 45.0f, 150.0f, B))
				{
					return true;
				}
			}
			return false;
		};
		if (bFits && (bFlying || (Probe.FloorBelow(Centre + FVector(0.0, 0.0, 5.0), 65.0f, Stand) && Mobile(Stand))))
		{
			return EStand::Free;
		}
		// below: straight down from where the visitor is (only if not inside the masonry)
		float Best = TNumericLimits<float>::Max();
		FVector Found;
		if (bFits && !bFlying && Probe.FloorBelow(Centre, MaxDrop, Stand) && Mobile(Stand))
		{
			Best = FVector::Dist(Stand, Centre);
			Found = Stand;
		}
		// beside: rings of growing radius, the first ring with floor wins (unless the floor below is nearer). In each
		// column, the capsule comes down from MaxRise above until it meets floor within MaxRise below.
		constexpr float RingStep = 25.0f;
		// a floor on the far side of a wall counts only if the visitor (where it fits) can get there: straight, or
		// across and then down or up
		auto Reachable = [&](const FVector& S)
		{
			if (!bFits || Probe.Clear(Centre, S))
			{
				return true;
			}
			const FVector Across(S.X, S.Y, Centre.Z);
			const FVector Over(Centre.X, Centre.Y, S.Z);
			return (Probe.Fits(Across) && Probe.Clear(Centre, Across) && Probe.Clear(Across, S))
				|| (Probe.Fits(Over) && Probe.Clear(Centre, Over) && Probe.Clear(Over, S));
		};
		for (float R = RingStep; R <= MaxSide && R < Best; R += RingStep)
		{
			const int32 N = FMath::Clamp(FMath::CeilToInt(2.0f * PI * R / 40.0f), 8, 96);
			float RingBest = TNumericLimits<float>::Max();
			FVector RingFound;
			for (int32 k = 0; k < N; ++k)
			{
				const float A = 2.0f * PI * k / N;
				const FVector Column = Centre + FVector(R * FMath::Cos(A), R * FMath::Sin(A), 0.0);
				// from the top of the reach downwards: every floor in the column within MaxRise up or down
				for (float Up = MaxRise; Up >= -MaxRise; Up -= 50.0f)
				{
					const FVector Top = Column + FVector(0.0, 0.0, Up);
					if (!Probe.Fits(Top))
					{
						continue;
					}
					if (!Probe.FloorBelow(Top, Up + MaxRise + 1.0f, Stand))
					{
						break;    // nothing under this pocket within reach
					}
					const float D = FVector::Dist(Stand, Centre);
					if (D < RingBest && Reachable(Stand) && Mobile(Stand))
					{
						RingBest = D;
						RingFound = Stand;
					}
					// on below that floor's slab
					Up = FMath::Min(Up, static_cast<float>(Stand.Z - Centre.Z)) - 2.0f * Probe.HalfHeight;
				}
			}
			if (RingBest < Best)
			{
				Best = RingBest;
				Found = RingFound;
				break;
			}
		}
		if (Best < TNumericLimits<float>::Max())
		{
			OutCentre = Found;
			return EStand::Moved;
		}
		// none below or beside: a floor overhead (from the cellars of one state to the arena floor of the other),
		// within 15 m straight up
		if (!bFlying)
		{
			for (float Up = 50.0f; Up <= 1500.0f; Up += 25.0f)
			{
				const FVector P = Centre + FVector(0.0, 0.0, Up);
				if (Probe.Fits(P) && Probe.FloorBelow(P, 60.0f, Stand) && Stand.Z > Centre.Z + 10.0f && Mobile(Stand))
				{
					OutCentre = Stand;
					return EStand::Moved;
				}
			}
		}
		// no floor: fly. If in the masonry, out to the nearest place where the capsule fits.
		if (!bFits)
		{
			for (float R = RingStep; R <= MaxSide; R += RingStep)
			{
				const int32 N = FMath::Clamp(FMath::CeilToInt(2.0f * PI * R / 40.0f), 8, 96);
				for (int32 k = 0; k < N; ++k)
				{
					const float A = 2.0f * PI * k / N;
					for (const float Dz : {0.0f, R, -R})
					{
						const FVector P = Centre + FVector(R * FMath::Cos(A), R * FMath::Sin(A), Dz);
						if (Probe.Fits(P))
						{
							OutCentre = P;
							return EStand::Fly;
						}
					}
				}
			}
		}
		return EStand::Fly;
	}
}
