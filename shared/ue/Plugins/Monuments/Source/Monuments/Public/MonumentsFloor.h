// Where a visitor's capsule can stand. Used after the world changes under the visitor (the Colosseum's
// switch between past and present) and by the tests.

#pragma once

#include "CoreMinimal.h"
#include "CollisionQueryParams.h"

class UWorld;

namespace Monuments
{
	enum class EStand : uint8
	{
		Free,     // the capsule fits where it is and has floor under it (or was flying and fits): nothing to do
		Moved,    // moved to the nearest free floor below or beside
		Fly,      // no free floor near: left (or nudged out of the masonry) in the air, to fly
	};

	MONUMENTS_API const TCHAR* StandName(EStand S);

	struct MONUMENTS_API FCapsuleProbe
	{
		FCapsuleProbe(UWorld* InWorld, float InRadius, float InHalfHeight, const AActor* Ignore = nullptr);

		UWorld* World;
		float Radius;
		float HalfHeight;
		/** Floors steeper than this (the walkable limit of the character movement, about 44.8 degrees) are not floor. */
		float WalkableZ = 0.71f;
		FCollisionQueryParams Params;

		/** The capsule (centre at P) overlaps nothing. */
		bool Fits(const FVector& P) const;
		/** Sweeps the capsule from P straight down at most Drop cm; on walkable floor gives the centre where it would
		 * stand (2 cm above the floor, as the character movement keeps it). False if P is in the masonry. */
		bool FloorBelow(const FVector& P, float Drop, FVector& OutCentre, float* OutFloorZ = nullptr) const;
		/** The capsule moves from A to B without hitting anything. */
		bool Clear(const FVector& A, const FVector& B) const;
	};

	/** Puts a capsule centred at Centre on free floor: if it is in the masonry or above a void, the nearest free floor
	 * below it (up to MaxDrop) or beside it (up to MaxSide away, within MaxRise up or down) is taken, whichever is
	 * nearer. bFlying: a visitor already flying only has to fit. OutCentre is where the capsule should go. */
	MONUMENTS_API EStand FindFreeFloor(const FCapsuleProbe& Probe, const FVector& Centre, bool bFlying, FVector& OutCentre,
		float MaxDrop = 6000.0f, float MaxSide = 1000.0f, float MaxRise = 300.0f);
}
