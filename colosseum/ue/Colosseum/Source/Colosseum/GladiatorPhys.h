// A physics rig for one gladiator: every man of the four bouts is drawn through it (-ColosseumNoPhysBodies: none; PLAN.md
// "Physics contact prototype (2026-12-17)", "Physics contact, round 2" and "Physics contact for all gladiators").
//
// The arena still decides the fight (its contact solve, the blows, the falls); what is drawn of each man
// goes through Chaos instead of the hand-written settling. Each man is a ragdoll of simple bodies on his drawn bones,
// the shapes the arena's own contact solve uses (BuildShape): the trunk (pelvis to chest, and across the chest), the
// head in its helmet with its crest, upper arms, forearms, fists, thighs, shins and feet; the shield the five slabs of
// its curved board and its boss, the weapon its blade. Ball joints hold the body together; the shield and the weapon
// are locked to their fists. Physics Control world-space controls drive every body towards where the arena's pose puts
// it (the pose without the contact solve's own moves of the fists and the board), strongly, so the motion is the
// choreography's and only contact is the solver's; when a man falls the drives are let down over a few ticks, so he
// drops and lands on the sand, and raised again as he gets up; while he falls and lies the joints stay where they were
// on the bodies when he went down (the falling target's own re-bending is not fed into them as knocks), and follow
// back as he rises. The bodies collide with the other man's bodies and kit
// and with the sand; a man's own kit with his own body (not the weapon's forearm) and with each other; his arms with
// his trunk, head and legs, and his legs with his trunk and arms (not limb with limb of the same kind).
//
// What comes out is each body's move off its target this tick (GetDelta: the world transform that takes the body's
// target to where the body is), which AGhostGladiator applies to the bones each body carries.
//
// Chaos does not give the same result twice (contact amplifies its rounding), so a take is made reproducible by
// recording: -ColosseumPhysRecord simulates and saves, every tick, each body's place relative to its target, with
// the target itself and what the fight has decided (AColosseumArena::GetFightKey), to Content/Data/phys_fig<N>.bin.
// The recording is then replayed by the film (-ColosseumPhysLive simulates instead; the walk-through always simulates, so
// the packaged apps leave the recordings out: Config/DefaultPakFileRules.ini): each
// body put at its recorded place relative to this tick's target, interpolated between the recorded ticks by the arena's
// clock, so a different tick rate takes the in-between places. Replay stops, and live physics takes over from the pose
// it had reached, as soon as the fight is not the recorded one: another decision than recorded, a target more than
// 6 cm off the recorded one, the clock outside the recording, or a recording of another rig version.

#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "ColosseumArena.h"
#include "GladiatorPhys.generated.h"

class UBoxComponent;
class UPhysicsConstraintComponent;
class UPhysicsControlComponent;
class UShapeComponent;

UCLASS()
class COLOSSEUM_API UGladiatorPhysRig : public UActorComponent
{
	GENERATED_BODY()

public:
	UGladiatorPhysRig();

	enum class EMode : uint8 { Live, Record, Replay };

	/** Which man of the pair (0 or 1: his collision channels and his recording) and his type; the mode from the command
	 * line (and the recording read, for replay). */
	void Setup(int32 InSide, AColosseumArena::EKind InKind);
	/** This tick's target (before physics): the arena's pose, and its joints on the bones as it is drawn, where the
	 * bodies go; the arena's clock and fight key (for the recording). Live: builds the rig on the first call, then sets
	 * the controls. Replay: the bodies' places looked up. */
	void Drive(const AColosseumArena::FSkel& Pose, const AColosseumArena::FSkel& OnBones, float Dt, float ArenaClock, uint32 FightKey, bool bLandingBlow = false);
	/** Off (he is not shown): no ticks, and the bodies held where they are; on again, they go on as they were, place and
	 * speed. */
	void SetRunning(bool bOn);
	/** Where the drawn wrists are in this tick's target (before Drive): the forearms end there, the fists turn there. */
	void SetWrists(const FVector& W0, const FVector& W1) { Wrist[0] = W0; Wrist[1] = W1; }
	/** The target pose in (the arena's joints), moved with the bodies out (after physics). */
	void Read(AColosseumArena::FSkel& S) const;
	/** Each body's move off its target this tick (world; identity for a body the type has not got). */
	const TArray<FTransform>& GetDelta() const { return Delta; }
	// where each body was driven this tick (world): with GetDelta, where each body is (Target * Delta)
	const TArray<FTransform>& GetTarget() const { return Target; }
	bool IsReplaying() const { return Mode == EMode::Replay; }

	/** This tick's target joints on the drawn bones (Drive). */
	const AColosseumArena::FSkel& GetOnBones() const { return Drawn; }

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

	enum EBody { BTrunk, BHead, BUpper0, BUpper1, BFore0, BFore1, BFist0, BFist1, BThigh0, BThigh1, BShin0, BShin1, BFoot0, BFoot1, BShield, BWeapon, BNum };

	/** One recorded tick: the arena's clock and fight key, and per body its target's place and its own relative to it. */
	struct FTick
	{
		float Clock = 0.0f;
		uint32 Key = 0;
		FVector3f At[BNum];
		FQuat4f Rel[BNum];
		FVector3f RelAt[BNum];
	};

private:
	void Build(const AColosseumArena::FSkel& S);
	UPhysicsConstraintComponent* Join(int32 A, int32 B, const FVector& At, int32 JMode);
	void Teleport(const TArray<FTransform>& To);
	/** After the physics step: Delta from the bodies (and the tick recorded). */
	void Sample();
	/** Replay: the recorded place of each body for this tick's target T, at the arena's clock; false (and why, logged)
	 * where the recording does not hold for it. */
	bool Lookup(const TArray<FTransform>& T, float ArenaClock, uint32 FightKey, TArray<FTransform>& Bodies) const;
	FString RecordingPath() const;
	bool LoadRecording();
	void SaveRecording() const;

	int32 Side = 0;                      // the figure's index
	// (the collision channels by the man's place in his bout: the two of a bout collide; bouts are far apart)
	int32 Slot() const { return Side % 2; }
	AColosseumArena::EKind Kind = AColosseumArena::EKind::Murmillo;
	EMode Mode = EMode::Live;
	bool bBuilt = false;
	bool bRunning = true;
	struct FHeld { FTransform At = FTransform::Identity; FVector Vel = FVector::ZeroVector, Spin = FVector::ZeroVector; };
	TArray<FHeld> Held;                  // each body as it was when stopped (SetRunning)
	UPROPERTY()
	TArray<TObjectPtr<UShapeComponent>> Bodies;
	UPROPERTY()
	TArray<TObjectPtr<UShapeComponent>> Welded;
	TArray<TObjectPtr<UShapeComponent>> WeaponShapes;    // the weapon's body and its welded shapes
	bool bWeaponPasses = false;                          // the weapon passing the other man's kit (a landing blow)
	TArray<TObjectPtr<UShapeComponent>> ShieldShapes;    // the board's body and its welded shapes
	bool bBoardLoose = false;                            // the board laid down: clear of his own body
	bool bWeaponLoose = false;                           // the weapon struck from his hand (or just taken up again): solid to nothing
	bool bLegsPassBoard = false;                         // his legs pass his own board (down, or the board laid down)
	float WeaponHold = 0.0f;                             // taken up again: how long it stays clear of everything
	float TakeUpTime = 0.0f;                             // how long the board has been on its way down to the sand or back up to the fist
	FTransform GripRel = FTransform::Identity;           // the board in the fist as gripped (the weld's own hold)
	FTransform LetGoAt = FTransform::Identity;           // where the board was let go
	FTransform ShieldDrive = FTransform::Identity;       // where the board's drive takes it (its target, but as it glides down)
	bool bTakingUp = false;                              // the board on its way back up to the fist
	float LooseHold = 0.0f;                              // how much longer the board, gripped again, stays clear of his body
	UPROPERTY()
	TArray<TObjectPtr<UPhysicsConstraintComponent>> Joints;
	UPROPERTY()
	TObjectPtr<UPhysicsConstraintComponent> Grip;
	TObjectPtr<UPhysicsConstraintComponent> WeaponGrip;   // the weapon locked in the fist that holds it
	int32 WeaponFist = 1;                                 // which: the net fighter's left until the net is cast
	UPROPERTY()
	TObjectPtr<UPhysicsControlComponent> Control;
	UPROPERTY()
	TObjectPtr<UBoxComponent> Ground;
	struct FBall { TObjectPtr<UPhysicsConstraintComponent> C; int32 A, B, Point, Side; FVector L1 = FVector::ZeroVector, L2 = FVector::ZeroVector, V1 = FVector::ZeroVector, V2 = FVector::ZeroVector; bool bHave = false; bool bLimited = false; };
	TArray<FBall> Balls;                 // the ball joints, and where on the target each is (0 neck, 1 shoulder, 2 elbow, 3 wrist, 4 hip, 5 knee, 6 ankle)
	TArray<FName> Names;
	TArray<FTransform> Target;           // where the controls drive each body this tick (world)
	TArray<FTransform> Delta;            // each body's move off its target this tick (world)
	AColosseumArena::FSkel Drawn;        // this tick's target joints on the drawn bones
	FVector Wrist[2] = {FVector::ZeroVector, FVector::ZeroVector};
	float Strength[BNum];                // the drives' multipliers: 1 standing, low while he falls and lies
	bool bGripHeld = true;
	float Clock = 0.0f;
	float LastArenaClock = 0.0f;
	uint32 LastKey = 0;
	TArray<FTick> Recorded;              // Record: what is saved; Replay: what was loaded
	float RecordedDt = 0.0f;
	int32 Replayed = 0;
	bool bFellBack = false;
};
