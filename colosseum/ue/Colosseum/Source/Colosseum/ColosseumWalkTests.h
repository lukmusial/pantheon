// -ColosseumWalkTest=<folder>: the walk-through's collision and switch tests, in both states, then quit.
//   reach    where the visitor gets on foot from the start (a flood with the character movement's rules); which
//            viewpoints and hidden mosaics that reaches; reach_<state>.csv for tools (shared/tools/reach_map.py)
//   leak     capsule floods from inside the piers and walls (shared MonumentsLeakTest): none may get out
//   switch   at every viewpoint, the real switch (T): standing on free floor, or flying, afterwards
//   random   at random places from the reach flood (-ColosseumWalkRandom=<n> each state, default 100): the
//            switch's standing rule, then: not falling, not stuck (can move)
//   route    walks with the real character movement along the routes of colosseum/tools/walk_routes.txt (or
//            -ColosseumWalkRoutes=<file>): from each route's first point the visitor is pushed towards each next point
//            in turn; PASS when it reaches the last, FAIL where it stops making headway (stuck, blocked, falling)
//   hide     (only when asked) the games hidden and shown again at random moments of the salute and the fights, up to
//            the arena clock -ColosseumHideClock=<s> (default 150): the state set directly, the ghosts off, both
//            many times in a row, the real switch and T pressed during it. While hidden the arena's clock and the bodies
//            must stand still; shown again no body may jump more than the fights' own quickest change of a tick
//            (with -ColosseumRunLog the BlowLog and PhysLog lines must also be those of a run never hidden, with the same
//            sound setting: the salute's length goes by its voices)
//   probe    (only when asked) -ColosseumProbe=<file>: rays "name x y z tx ty tz" (Blender metres) traced against
//            the state's collision; hits, normals and what was hit go to probe_<state>.txt (for placing things)
// The same file's "target" lines are places the reach test reports as reached or not (a vomitorium onto each
// maenianum, the top gallery, the hypogeum's entrances, the temple's pronaos).
// -ColosseumWalkTests=reach,leak,switch,random,route,probe picks some (default all but probe). Report: <folder>/walk_test.txt.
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
	enum class EPhase : uint8 { Start, Ready, Hide, Reach, Leak, Switch, Random, Route, NextState, Done };

	void Say(const FString& Line);
	void RunReachTest();
	void RunLeakTest();
	void RunProbe();
	bool TickSwitch(float DeltaSeconds);
	bool TickHide();
	bool TickRandom(float DeltaSeconds);
	bool TickRoute(float DeltaSeconds);
	void LoadRoutes();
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

	// hide
	struct FGhostSample { TArray<FVector> Last, Step; };
	TMap<int32, FGhostSample> Ghosts;     // by figure
	FRandomStream HideRand{42};
	int32 HideKind = -1;                  // what is under way (-1: nothing)
	int32 HideFrames = 0;                 // frames until its next step
	int32 HideCount = 0, HiddenFrames = 0, ShownFrames = 0;
	int32 HidePresses = 0;
	float HideNext = 1.0f;                // the arena clock of the next one
	float HideClock = -1.0f;              // the arena clock at the last tick
	bool bWasHidden = false;
	float WorstPlain = 0.0f, WorstShown = 0.0f, WorstHidden = 0.0f, ClockHidden = 0.0f;
	int32 HideSalute = 0, HideFight = 0, BadBones = 0;

	// routes and reach targets (colosseum/tools/walk_routes.txt; Blender metres, feet)
	struct FWalkRoute
	{
		FString Name;
		FName State;
		TArray<FVector> Points;
	};
	struct FWalkTarget
	{
		FString Name;
		FName State;
		FVector Feet;
	};
	bool bRoutesLoaded = false;
	TArray<FWalkRoute> Routes;
	TArray<FWalkTarget> Targets;
	TArray<FWalkTarget> Starts;   // more places the reach flood starts from (walk_routes.txt "start")
	int32 Waypoint = 0;
	float BestDist = 0.0f, SinceBest = 0.0f;
	int32 RoutePassed = 0, RouteFailed = 0;
};
