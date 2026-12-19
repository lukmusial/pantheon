// Finds holes in a building's shell that the visitor can slip through (generalised from the Pantheon's
// -PantheonLeakTest).
//
// Walls are modelled as shells or solids with hollows inside (the space within a pier, a drum, a seating block).
// The test starts the visitor's capsule inside such hollows and floods outwards cell by cell with capsule sweeps
// against the level's collision; a flood that reaches open space (which the game names) has found a way in,
// and its path is written out in Blender metres, so the hole can be found and closed.

#pragma once

#include "CoreMinimal.h"

class UWorld;

namespace Monuments
{
	struct FLeakSeed
	{
		FString Name;
		FVector Blender;   // metres, Blender axes
	};

	struct FLeakOptions
	{
		float Step = 25.0f;            // cm between cells
		int32 CellLimit = 2000000;     // per seed
		float MinZ = -100000.0f;       // cm: cells below or above are not followed
		float MaxZ = 100000.0f;
		/** Above 0: a seed counts only if rays from it in the four horizontal directions and up all meet a face within
		 * this many cm (it is inside a solid, not in a gap where a wall of the other state stood). */
		float EnclosedWithin = 0.0f;
		const AActor* Ignore = nullptr;   // the visitor itself
		/** Where the visitor may legitimately be (Blender metres in), or nullptr inside the masonry's hollows. */
		TFunction<const TCHAR*(const FVector&)> OpenSpace;
		/** Pairs of points (Blender metres) that the capsule must not pass between (a wall) and that it must (a floor),
		 * as a check that collision is there at all: name, from, to, should block. */
		TArray<TTuple<FString, FVector, FVector, bool>> SelfTests;
	};

	/** Runs the flood from every seed; writes the report to OutFile (and the log). Returns the number of leaking seeds,
	 * or -1 if a self-test failed. */
	MONUMENTS_API int32 RunLeakTest(UWorld* World, float CapsuleRadius, float CapsuleHalfHeight, const TArray<FLeakSeed>& Seeds,
		const FLeakOptions& Options, const FString& OutFile, const FString& Title = FString());
}
