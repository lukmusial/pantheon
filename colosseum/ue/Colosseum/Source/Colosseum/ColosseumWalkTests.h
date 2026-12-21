// -ColosseumWalkTest=<folder>: the walk-through's collision and switch tests, in both states, then quit.
//   reach    where the visitor gets on foot from the start (a flood with the character movement's rules); which
//            viewpoints and hidden mosaics that reaches; reach_<state>.csv for tools (shared/tools/reach_map.py)
//   leak     capsule floods from inside the piers and walls (shared MonumentsLeakTest): none may get out
//   switch   at every viewpoint, the real switch (T): standing on free floor, or flying, afterwards
//   random   at random places from the reach flood (-ColosseumWalkRandom=<n> each state, default 100): the
//            switch's standing rule, then: not falling, not stuck (can move)
//   probe    (only when asked) -ColosseumProbe=<file>: rays "name x y z tx ty tz" (Blender metres) traced against
//            the state's collision; hits, normals and what was hit go to probe_<state>.txt (for placing things)
// -ColosseumWalkTests=reach,leak,switch,random,probe picks some (default all but probe). Report: <folder>/walk_test.txt.
// -MonumentsFastWaits: each settling wait (after a teleport, a switch) ends once the visitor is at rest
// (Monuments::FRestCheck: on the floor or flying, under 1 cm/s for 10 frames), the old fixed time staying the upper
// limit, and a random place's pushing ends once it has moved 25 cm. Without it the waits are fixed, as before.
// Fast runs: colosseum/tools/walk_tests.sh.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Monuments.h"
#include "MonumentsReach.h"
#include "ColosseumWalkTests.generated.h"

class AColosseumTime;
class AColosseumVisitor;

UCLASS()
class COLOSSEUM_API AColosseumWalkTests : public AActor
{
	GENERATED_BODY()

public:
	AColosseumWalkTests();

	virtual void Tick(float DeltaSeconds) override;

	FString Dir;
	TObjectPtr<AColosseumTime> Time;

private:
	enum class EPhase : uint8 { Start, Ready, Reach, Leak, Switch, Random, NextState, Done };

	void Say(const FString& Line);
	void RunReachTest();
	void RunLeakTest();
	void RunProbe();
	bool TickSwitch(float DeltaSeconds);
	bool TickRandom(float DeltaSeconds);
	AColosseumVisitor* Visitor() const;
	FName StateName() const;

	EPhase Phase = EPhase::Start;
	int32 StateIndex = 0;      // 0 past, 1 ruin
	float Wait = 0.0f;
	int32 ReadyFrames = 0;
	TSet<FString> Tests;
	Monuments::FReachResult Reach[2];

	// switch and random
	int32 Item = -1;
	int32 SubStep = 0;
	float ItemTime = 0.0f;
	FVector FixedAt;
	FVector Before;
	float MaxMove = 0.0f;
	Monuments::FRestCheck Rest;   // ends a settling wait early once the visitor is at rest
	TArray<FVector> Spots;
	int32 Passed = 0, Failed = 0;
	FString ItemInfo;
};
