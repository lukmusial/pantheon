// Where the visitor can get on foot: a flood over standing places, from the start, with the character
// movement's rules (steps up to StepUp, walkable floor up to about 45 degrees, walking off ledges of up to
// MaxDrop), checked with capsule sweeps against the level's collision.
//
// It answers "can every hidden mosaic be reached on foot", gives random places to stand for the tests, and
// shows (as a map) where the walls or floors let the visitor through where they should not.

#pragma once

#include "CoreMinimal.h"

class UWorld;

namespace Monuments
{
	struct FReachOptions
	{
		float Spacing = 50.0f;       // cm between columns
		float StepUp = 45.0f;        // the character movement's MaxStepHeight
		float MaxDrop = 150.0f;      // walking off a ledge onto floor at most this far below
		FBox Bounds = FBox(FVector(-30000.0), FVector(30000.0));   // cm, Unreal axes
		int32 NodeLimit = 3000000;
		int32 Threads = 0;           // 0: as many as the task graph has; 1: on the game thread only
		TArray<FVector> Starts;      // feet, cm
		const AActor* Ignore = nullptr;   // the visitor itself
	};

	struct MONUMENTS_API FReachResult
	{
		TArray<FVector> Feet;        // cm: the floor point of each standing place
		TArray<int32> Parent;        // the place it was reached from (-1 at a start)
		double Seconds = 0.0;
		bool bLimit = false;
		float Spacing = 50.0f;

		/** The standing place nearest Feet within MaxSide (cm, across) and MaxUp (cm, up or down), or -1. */
		int32 Nearest(const FVector& InFeet, float MaxSide, float MaxUp) const;
		/** The way from a start to that place, feet positions. */
		TArray<FVector> PathTo(int32 Node) const;
		/** Writes x,y,z in Blender metres, one place a line. */
		bool Save(const FString& File) const;

	private:
		mutable TMultiMap<FIntPoint, int32> Columns;
		void Index() const;
	};

	struct FCapsuleProbe;
	/** One step of the flood's walk from Feet to the column at Target: the new feet, or false and why. */
	MONUMENTS_API bool ReachStep(const FCapsuleProbe& Probe, const FVector& Feet, const FVector2D& Target, float StepUp, float MaxDrop, FVector& Out,
		FString* Why = nullptr);

	MONUMENTS_API void RunReach(UWorld* World, float CapsuleRadius, float CapsuleHalfHeight, const FReachOptions& Options, FReachResult& Out);
}
