// The walk-through's start: the visitor arrives as the gladiators did, by the west gate passage (bay 40, on the
// long axis), standing in it about 28 m back from the sand and facing the arena, in c. 130 AD with the crowd on.
//
// Walking in, the crowd's excitement (AColosseumArena::SetExcitement: the cheering in the crowd's shader and the
// sound's murmur to cheer) follows the distance to the arena's edge, back as well as forth. On the first step onto
// the sand: a roar, the herald announces the emperor, Hadrian raises his hand, the eight on the line before his box
// salute him ("Ave, Imperator, morituri te salutant"), and the fights start as in the games' loop (StartProgramme).
// Until then the games are held, the eight waiting on the line. It plays once a visit to 130 AD: switching to today
// and back, the ghosts off and on, or stepping off the sand and on again do not replay it; walking back out along
// the passage (RearmMetres from the sand) holds the games again for the next arrival. Leaving the passage any other
// way before arriving (Tab, flying, out of the far end) lets the games start on their own, as before.
// The controls stay free all along.
//
// Not with the fixtures, which keep the old start (AColosseumVisitor::StartTransform): -ColosseumTour, -Shots=,
// -InvaderTour=, -WalkTest=, -ColosseumTrace, nor with -ColosseumNoArrival.
// -ColosseumArrivalTest=<dir>: walks in on its own and writes arrival.csv (distance, excitement, the crowd bed),
// events.txt, summary.txt, stills (start, half, edge, salute) and the sound (mix_ue.wav) there, then quits.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumArrival.generated.h"

class AColosseumSound;
class AColosseumTime;

UCLASS()
class COLOSSEUM_API AColosseumArrival : public AActor
{
	GENERATED_BODY()

public:
	AColosseumArrival();

	virtual void Tick(float DeltaSeconds) override;

	/** The walk-through starts in the passage (not with a fixture or -ColosseumNoArrival). */
	static bool Wanted();
	static FTransform StartTransform();

	TWeakObjectPtr<AColosseumTime> Time;
	TWeakObjectPtr<AColosseumSound> Sound;

	// Blender metres: the arena's floor is an ellipse of 83 x 48 m; the passage runs west from its end along y = 0
	static constexpr double ArenaA = 41.5;
	static constexpr double ArenaB = 24.0;
	static constexpr double StartBack = 28.0;      // the start, back from the sand
	static constexpr double PassageEnd = 97.0;     // the outer face of the building, past the facade's 94 m
	static constexpr double PassageHalfWidth = 6.0;
	static constexpr double RearmMetres = 20.0;
	static constexpr double CheerMetres = 30.0;    // the crowd's murmur from here, rising to a cheer at the edge

protected:
	virtual void BeginPlay() override;

private:
	enum class EZone : uint8 { Passage, Sand, Elsewhere };
	enum class EState : uint8 { Waiting, Playing, Done };
	EZone Where(double& Distance) const;
	static float CheerFor(double Distance);
	void Begin();
	void TickPlaying();
	void Event(const FString& What);

	EState State = EState::Waiting;
	float Clock = 0.0f;
	float ElsewhereFor = 0.0f;
	float ReadyFor = 0.0f;
	bool bSettled = false;
	// the arrival's timeline, seconds from the step onto the sand
	float SinceSand = 0.0f;
	float HeraldAt = 2.0f;
	float EmperorAt = 0.0f;
	float RaiseAt = 0.0f;
	float VoicesAt = 0.0f;
	float FightsAt = 0.0f;
	int32 Step = 0;
	int32 Plays = 0;

	// -ColosseumArrivalTest
	void TickTest(float DeltaSeconds);
	void Shoot(const FString& Name);
	FString TestDir;
	FString Csv;
	FString Events;
	int32 Phase = 0;
	float PhaseTime = 0.0f;
	float RowTime = 0.0f;
	bool bRecording = false;
	TSet<FString> Shot;
	double LastDistance = 0.0;
	int32 PlaysBefore = 0;
	float WalkFrameMs = 0.0f;
	int32 WalkFrames = 0;
	float SandAt = -1.0f;
	double RecordStart = 0.0;   // FPlatformTime: the recording runs in real time, the games by the engine clock
	TMap<FString, float> Times;
};
