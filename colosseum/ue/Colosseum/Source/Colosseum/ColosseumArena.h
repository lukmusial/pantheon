// The games in the arena, as ghosts of mist: four pairs of gladiators fighting at once, in the classic matchings
// (moves, stances and timings: reference/fighting.md):
//   murmillo (large curved scutum, gladius, fish-crested brimmed helmet, one greave) against thraex (small square
//     parmula, curved sica, griffin-crested helmet, high greaves over quilted leggings);
//   retiarius (no helmet, the galerus on his left shoulder, net and trident) against secutor (scutum, gladius,
//     the smooth egg-shaped helmet with small eye holes);
//   hoplomachus (small round shield, spear, crested helmet, quilted leggings, two greaves) against murmillo;
//   provocator against provocator (rectangular scutum, gladius, visored helmet, the crescent breastplate).
// Normally one pair fought at a time; group bouts are attested and the Zliten and Nennig mosaics show pairs side by
// side. No referee (the user's choice): the pairs break apart on their own.
//
// A figure is not a mesh. Each tick the arena poses it from a few joints of its own (no skeleton asset): the
// pelvis over the feet, the spine leaning into the fight, the arms by two-bone IK towards hand targets, the legs
// by IK to feet that stay planted until the body has moved off them. Round the joints it lays tapered capsules
// (body, kit, weapons) that go into a small float texture, three rows per figure, which
// /Game/Runtime/M_GhostMist marches as a volume of mist on a camera-facing quad per figure.
//
// Motion comes from moves (fighting.md, "Move list for animation"): a move is a few key poses (pelvis height and
// lunge, steps of the front and rear foot, lean, the turn of the shoulders, the hands, the blade, the shield's
// tilt, the net) at times in seconds, in the stance's frame: forward towards the opponent, left, up, from the
// ground between the feet. The pose is a smooth curve through the keys (Catmull-Rom), so the body passes
// through them without stopping, and the shown pose follows it through springs, the hands quicker than the
// trunk, which gives follow-through and overlap. Under everything run breathing, a slow shift of weight and small
// drifts of the guard.
//
// Each pair has a director of its own, the same on every run (seeded): they circle at their own range, the
// attacker closes to the distance his move needs and plays one to three moves chained, the defender answers
// with the matching cover (shield up, shield down and the leg withdrawn, brace, step back), sometimes counters;
// now and then a blow lands. After a hit the pair break apart; a fighter hit often enough lowers his weapon,
// drops to one knee and raises a finger to the emperor's box (ad digitum), then rises and fights on. Blows and
// hits raise the crowd's excitement, and a hit sends a wave of cheering round the cavea (AColosseumCrowd::SetMood).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumArena.generated.h"

class AColosseumCrowd;
class AGhostGladiator;
class AStaticMeshActor;
class UMaterialInstanceDynamic;
class UTexture2D;

UCLASS()
class COLOSSEUM_API AColosseumArena : public AActor
{
	GENERATED_BODY()

public:
	AColosseumArena();

	virtual void Tick(float DeltaSeconds) override;

	void SetShown(bool bInShown);
	void SetCrowd(AColosseumCrowd* InCrowd) { Crowd = InCrowd; }

	/** Where a bout is (the pair's midpoint, world cm); -1: the lead bout (murmillo and thraex, before the box),
	 * or the middle of the line while they salute. */
	FVector GetFightCentre(int32 Bout = -1) const;

	/** For the film (AColosseumGameMode): the eight stand in a line before the emperor's box, weapons down or
	 * raised in salute, until StartBout; then each pair goes to its own part of the arena and fights. */
	void HoldSalute(bool bInstant = true);
	void SetSaluteRaised(bool bRaised);
	/** The pairs go to their places: the weapons come down first (once the salute's shout is over), and each pair
	 * sets off half a second after both its men stand at attention again. */
	void StartBout();
	/** From the sound: the gladiators' shout starts in Delay seconds and lasts Length; the weapons stay up until it
	 * ends, and each pair thrusts its weapons on the shout's words: Words, seconds from its start, pair after pair,
	 * WordsPerPair each. */
	void SaluteVoices(float Delay, float Length, const TArray<float>& Words, int32 WordsPerPair);
	/** For the walk-through: the games run on their own, in a loop. The eight walk to the line before the box and
	 * salute the emperor, who answers; then the pairs fight for some minutes (-ColosseumFightMinutes=, 4 by
	 * default), and once nobody is on the ground they walk back to the line for the next greeting. */
	void StartProgramme(bool bHeld = false);
	/** The walk-through's start (AColosseumArrival): held, the eight wait on the line before the box and nothing
	 * goes on until ResumeProgramme starts the fights. HoldProgramme ends a running cycle first (the fights, then
	 * the walk back to the line); the excitement is set from outside while the visitor walks in. */
	void HoldProgramme();
	void ResumeProgramme(bool bGreeting = false);   // the fights now, or (bGreeting) the walk to the line and the greeting first
	bool IsProgrammeHeld() const { return Programme == EProgramme::Off; }
	void SetExcitement(float E) { Excitement = FMath::Clamp(E, 0.1f, 1.0f); }
	/** The next exchange of a bout (-1: the lead) starts now, and its first blow lands. */
	void ForceHit(int32 Bout = -1);
	/** What the sound needs: the crowd's mood, and how many blows have been caught on a shield or have landed. */
	float GetExcitement() const { return Excitement; }
	float GetWaveStrength() const { return WaveStrength; }
	int32 GetClashes() const { return Clashes; }
	int32 GetHits() const { return Hits; }
	/** The same per bout (AColosseumSound plays each at its own fight), the wave's azimuth (Unreal atan2(y, x)),
	 * and whether the eight stand in the line before the box, and with their weapons raised. */
	int32 GetNumBouts() const { return Bouts.Num(); }
	int32 GetBoutClashes(int32 Bout) const { return Bouts.IsValidIndex(Bout) ? Bouts[Bout].Clashes : 0; }
	int32 GetBoutHits(int32 Bout) const { return Bouts.IsValidIndex(Bout) ? Bouts[Bout].Hits : 0; }
	float GetWaveAngle() const { return WaveAngle; }
	bool IsSaluting() const { return bSaluting; }
	bool IsSaluteRaised() const { return bSaluteRaised; }
	/** The crowd falls quiet when the herald calls the gladiators on (HushCrowd, from AColosseumSound::Announce) or
	 * the weapons go up, and stays so until the salute's shout ends; then it roars (GetSaluteRoars counts those). */
	void HushCrowd();
	bool IsCrowdHushed() const { return bHush; }
	int32 GetSaluteRoars() const { return SaluteRoars; }

	enum class EKind : uint8 { Murmillo, Thraex, Retiarius, Secutor, Hoplomachus, Provocator };
	/** Where a blow is aimed on the other man (FMove::Aim); it lands there only when his cover is beaten. */
	enum class EAim : uint8 { None, Shield, RightThigh, LeftKnee, Flank, Shoulder, Face, Shin };

	/** A pose in the stance's frame: x forward to the opponent, y to the fighter's left, z up from the ground,
	 * from the middle between his feet; cm and degrees. */
	struct FPose
	{
		float PelvisZ = 80.0f;
		float Lunge = 0.0f;       // the pelvis forward of the stance's middle
		float Front = 0.0f;       // the front (left) foot's step forward
		float Rear = 0.0f;        // the rear (right) foot's step forward
		float Lean = 15.0f;       // the trunk forward
		float LeftFwd = 30.0f;    // the shoulders turned so the left one leads
		float Head = 0.0f;        // the head bowed
		float Kneel = 0.0f;       // 0 standing, 1 on the right knee
		FVector R = FVector(5.0, -22.0, 98.0);     // the weapon hand
		FVector L = FVector(32.0, 6.0, 98.0);      // the shield hand (the retiarius's left)
		FVector Blade = FVector(1.0, 0.0, 0.0);    // the weapon's direction from the weapon hand
		float Tilt = 0.0f;        // the shield's top tipped forward (+) or back (-)
		float Net = 0.0f;         // retiarius: 0 in the hand, 1 thrown and spread over the other
		float Grab = 0.0f;        // the left hand on the other (his shield's rim, or his weapon wrist): 0 none, 1 holding
		float Side = 0.0f;        // the trunk bent to his right (+) or left (-), degrees: a slip, a side-bend
		float Lat = 0.0f;         // the whole stance (feet, pelvis, hands) carried to his left (+) or right (-), cm: a stagger aside
		float Aside = 0.0f;       // the pelvis carried to his left (+) or right (-) of the stance, cm (as Lunge is forward)
		float Toe = 0.0f;         // both feet's toes raised, degrees (he goes over his heels)
		float Kick = 0.0f;        // the rear (right) foot kicking: 0 planted, 1 at the kick's mark (FFigure::KickAt)
		FPose Lerp(const FPose& B, float T) const;
	};

	/** A move: key poses at times (s). Impact is when the weapon (or shield) arrives; Gap the distance between
	 * the pelvises it is made from, and Close how far that shrinks during it (a press, a rush); Line where it
	 * aims (0 high, 1 middle, 2 low); Hit the chance that it lands. */
	struct FMove
	{
		FString Name;
		TArray<TPair<float, FPose>> Keys;
		float Impact = 0.3f;
		float Gap = 120.0f;
		float Close = 0.0f;
		int32 Line = 1;
		float Weight = 1.0f;
		float Hit = 0.12f;
		bool bStrike = true;      // false for covers, feints and steps
		bool bRelative = false;   // played on top of whatever guard he holds (the feints, probes and answers to them)
		float Push = 0.0f;        // contact: the speed (cm/s) it drives the other's body with at Impact
		uint8 Contact = 0;        // 0 none, 1 a push or bash, 2 the leading leg hooked, 3 a throw from the clinch
		uint8 Aim = 0;            // a blow's mark on the other when it lands (EAim); 0: none (a shield blow, a cover)
		float AimFrom = 0.0f;     // when the hand starts to be steered to the mark (s; it is there at Impact)
		float Length() const { return Keys.Num() ? Keys.Last().Key : 0.0f; }
		FPose Sample(float T) const;
	};


	/** GhostMH: the joints a figure is built from this tick, world cm (the same numbers the capsules are laid
	 * round), for driving a skinned body (AGhostGladiator). */
	struct FSkel
	{
		EKind Kind = EKind::Murmillo;
		FVector Pos, Fw, Rt;                         // the stance's middle on the ground and its frame
		FVector Pelvis, Waist, Chest, Neck, Head;    // Head: the middle of the head (the helmet's sphere)
		FVector Spine, Rs, Fs, HeadUp;               // the trunk's up, the shoulders' right and forward, the head's up
		FVector Sh[2], Elbow[2], Hand[2];            // left 0, right 1; the hands as the IK reached them
		FVector Hip[2], Knee[2], Ankle[2], Toe[2];
		FVector PelvisRt;                            // the hips' right (they turn ahead of the shoulders in a blow)
		FVector ArmSide[2], LegSide[2];              // the side each elbow and knee bends to (continuous, damped)
		FVector Ball[2];                             // the ball of each foot on the ground (or where it is in the air)
		FVector FootDir[2];                          // heel to toe, level
		float FootPitch[2] = {0.0f, 0.0f};           // degrees: + heel up (about the ball), - toe up (about the heel)
		bool Planted[2] = {true, true};              // on the ground and bearing weight (it does not slide)
		bool bGait = false;                          // walking or running: the feet pass each other
		int32 Balance = 0;                           // EBalance: 0 steady, 1 stumbling, 2 falling, 3 down, 4 getting up
		int32 Defeat = -1;                           // EDefeat of the fall under way (FFigure::Defeat; -1 none)
		FVector Blade;                               // the weapon's direction from the weapon hand
		FVector BladeEdge;                           // across the blade, the side the knuckles face: the gladius's edge, the sica's inner (concave) edge
		FVector ShieldC, ShieldU, ShieldR, ShieldF;  // the shield's middle (of its face; the grip is 5 cm behind it, in the fist) and frame
		bool bShieldDropped = false;
		bool bWeaponLoose = false;                   // the weapon out of his hand (knocked out of it, and not yet taken up)
		FVector WeaponAt = FVector::ZeroVector;      // where its grip is then (Blade and BladeEdge its turn)
		float Kneel = 0.0f, Appeal = 0.0f, Rest = 0.0f, Net = 0.0f;
		float Lean = 0.0f, Tilt = 0.0f;
		bool bHasNet = true;
		FVector NetFrom = FVector::ZeroVector, NetAt = FVector::ZeroVector;   // the thrown net: from the hand, to where it falls
		float NetTime = 0.0f;
	};
	int32 GetNumFigures() const { return Figures.Num(); }
	EKind GetKind(int32 Index) const { return Figures.IsValidIndex(Index) ? Figures[Index].Kind : EKind::Murmillo; }
	bool GetSkel(int32 Index, FSkel& Out) const;
	/** GhostMH: the mist of one figure on or off, and its density and glow (the arena's defaults: 0.035, 0.02). */
	void SetMist(int32 Index, bool bOn, float Density = -1.0f, float Glow = -1.0f);
	/** GhostMH, for tests: a bout's pair put at once at its home, facing each other at their range, circling. */
	void StartAtHome(int32 Bout);
	/** GhostMH, for tests: figure Who of a bout makes the named move of his list next (a knockdown if bDown). */
	bool ForceMove(int32 Bout, int32 Who, const FString& Name, bool bDown, float PushScale = 1.0f);
	/** GhostMH, for tests: a bout's phase (EPhase as a number: 1 approach, 2 circling, 3 closing, 4 attacking,
	 * 5 breaking off, 7 resting) and the move a figure is playing (empty for none). */
	int32 GetBoutPhase(int32 Bout) const;
	/** The arena's own clock (seconds it has ticked), as its logs print it. */
	float GetClock() const { return Clock; }
	/** What the fight of figure Fig's bout has decided so far, as a number: a CRC of its BlowLog decisions in order (each
	 * blow's attacker, move, mark and intent, and each fall), without their times or gaps. The physics recording
	 * (UGladiatorPhysRig) is only replayed while this is what it was when recorded. */
	uint32 GetFightKey(int32 Fig) const;
	/** Whether this figure is making a blow that is to land (the attack of a bout whose blow will hit): what is drawn
	 * of his weapon then passes the other man's board, as the arena's own contact solve lets it, to reach its mark. */
	bool IsLandingBlow(int32 Fig) const;
	/** A held shield's board by type, as the contact solve has it (cm): half width, half height, how far its edges curve
	 * back, its thickness; false for a type with none. */
	static bool GetBoard(EKind Kind, float& HalfW, float& HalfH, float& Sag, float& Thick);
	FString GetActionName(int32 Index) const;

protected:
	virtual void BeginPlay() override;

private:
	struct FPrim
	{
		FVector A, B;
		float RA, RB;
	};

	/** How a man is brought down (PLAN.md "Varied gladiator defeats (2026-12-18)"): knocked straight back over his heels;
	 * a kick into his shield, then over backwards; his weapon struck out of his hand, then back over a heel; a barge
	 * that sends him aside a step or two and down on his side. Each has its own stagger, fall, rise and rise to a knee
	 * (Reacts, from DefeatMoves). */
	enum class EDefeat : uint8 { Back, Kick, Disarm, Side, Num };
	static constexpr int32 DefeatMoves = 5;    // Reacts index of the first: then four a type (stagger, fall, rise, rise to a knee)

	/** A value that follows its target (critically damped). */
	struct FEase
	{
		float Value = 0.0f;
		float Velocity = 0.0f;
		float Target = 0.0f;
		void Step(float Dt, float SmoothTime);
		void Set(float V) { Value = Target = V; Velocity = 0.0f; }
	};
	struct FEase3
	{
		FEase X, Y, Z;
		void Set(const FVector& V) { X.Set(V.X); Y.Set(V.Y); Z.Set(V.Z); }
		void Aim(const FVector& V) { X.Target = V.X; Y.Target = V.Y; Z.Target = V.Z; }
		void Step(float Dt, float SmoothTime) { X.Step(Dt, SmoothTime); Y.Step(Dt, SmoothTime); Z.Step(Dt, SmoothTime); }
		FVector Get() const { return FVector(X.Value, Y.Value, Z.Value); }
	};

	/** Balance (reference/footwork.md, "Contact and wrestling"): the centre of mass against the feet. */
	enum class EBalance : uint8 { Steady, Stumble, Falling, Down, Rising };
	/** A foot, by the ball of the foot on the ground (reference/footwork.md). */
	enum class EStep : uint8 { None, Advance, Retreat, Lateral, Lunge, Recover, Adjust, Pivot, Gait };
	struct FFoot
	{
		FVector2D Pos = FVector2D::ZeroVector;     // the ball of the foot (the old planner: the ankle)
		FVector2D From = FVector2D::ZeroVector;
		FVector2D To = FVector2D::ZeroVector;
		float U = 1.0f;       // through the step; below 0 the weight leaving it, 1 on the ground
		float Lift = 0.0f;    // the ball's height off the ground
		float Yaw = 0.0f, FromYaw = 0.0f, ToYaw = 0.0f;   // degrees, heel to toe
		float Dur = 0.3f;     // the swing's length (s)
		float Arc = 4.0f;     // the swing's height (cm)
		float Pitch = 0.0f;   // degrees, + heel up
		float Rest = 0.0f;    // the heel's resting lift (degrees) once down
		float Load = 0.5f;    // its share of the weight (eased)
		float Down = 1.0f;    // seconds since it landed
		EStep Kind = EStep::None;
		bool Swinging() const { return U < 1.0f; }
	};
	/** How a type stands and steps (reference/footwork.md, "Parameters for the code"). */
	struct FStance
	{
		float Long = 58.0f;       // ball to ball along the line to the other, cm
		float Wide = 24.0f;       // ball to ball across it
		float FrontYaw = 10.0f;   // the lead toe turned in (towards the rear foot's side), degrees
		float RearYaw = 45.0f;    // the rear toe turned out
		float MaxStep = 40.0f;    // the longest ordinary step, cm
		float StepTime = 0.30f;   // a 30 cm step, s
		float Arc = 3.5f;         // the swing foot's height, cm
		float Bob = 1.0f;         // the pelvis's rise through a step, cm
		float Bounce = 0.0f;      // the constant light bounce on the balls of the feet, cm
		float BounceHz = 1.8f;
		float FrontLoad = 0.5f;   // the weight on the lead foot
		float RearHeel = 6.0f;    // the rear heel's lift at rest, degrees
		float FrontHeel = 0.0f;
		float Settle = 0.15f;     // the pelvis's spring, s
		float Prep = 0.06f;       // the weight shifted off a foot before it lifts, s
		float GaitSpeed = 170.0f; // above this the feet pass (a walk or run)
	};

	struct FFigure
	{
		EKind Kind = EKind::Murmillo;
		int32 Bout = 0;
		TWeakObjectPtr<AStaticMeshActor> Quad;
		TWeakObjectPtr<UMaterialInstanceDynamic> Mist;
		FVector2D Pos = FVector2D::ZeroVector;     // cm, on the arena floor: the middle of the stance
		FVector2D Vel = FVector2D::ZeroVector;
		float Yaw = 0.0f;                          // degrees
		FVector2D Goal = FVector2D::ZeroVector;
		float GoalYaw = 0.0f;
		float YawVel = 0.0f;                       // the turn's rate, degrees a second (eased in and out, not jumped to)
		float MaxSpeed = 150.0f;
		FFoot Feet[2];                             // left (front), right (rear)
		float SinceStep = 0.0f;
		bool bFeetKnown = false;
		FStance Stance;
		int32 Pending = -1;                        // the foot to follow the one in the air (the drag of a step-drag)
		float Quiet = 0.0f;                        // seconds with both feet down (for the small adjustments)
		float NextAdjust = 1.5f;
		FVector2D Body = FVector2D::ZeroVector;    // the pelvis over the ground: a damped path that leads the steps
		FVector2D BodyVel = FVector2D::ZeroVector;
		FEase BodyZ;                               // the pelvis's height above its pose (the bob, the leg's reach)
		FEase HipTurn;                             // degrees: the hips' turn ahead of the shoulders
		bool bGait = false;
		mutable FVector ArmSide[2] = {FVector::ZeroVector, FVector::ZeroVector};
		mutable FVector LegSide[2] = {FVector::ZeroVector, FVector::ZeroVector};
		mutable float SideClock = -1.0f;
		mutable float GroundLift = 0.0f;     // cm the whole body is raised so nothing of it goes below the sand (Joints)
		// what Settle did to him as shown: the shield's move and turn in the fist and the weapon hand's move, last tick's
		// (Was) and this tick's (Now); each tick starts from the last, so that what is shown moves on smoothly
		mutable float SettleClock = -1.0f;
		mutable FVector ShieldOffWas = FVector::ZeroVector, ShieldOffNow = FVector::ZeroVector;
		mutable FQuat ShieldTurnWas = FQuat::Identity, ShieldTurnNow = FQuat::Identity;
		mutable FVector WeaponOffWas = FVector::ZeroVector, WeaponOffNow = FVector::ZeroVector;
		mutable FVector HandWas[2][2] = {{FVector::ZeroVector, FVector::ZeroVector}, {FVector::ZeroVector, FVector::ZeroVector}};   // the fists as shown,
		mutable FVector HandNow[2] = {FVector::ZeroVector, FVector::ZeroVector};                                                 // last ticks and this
		mutable FQuat BoardWas[2] = {FQuat::Identity, FQuat::Identity};   // the board's turn as shown, last two ticks
		mutable FQuat BoardNow = FQuat::Identity;
		mutable bool bBoardWas = false;
		mutable FVector OutWas[2][2] = {{FVector::ZeroVector, FVector::ZeroVector}, {FVector::ZeroVector, FVector::ZeroVector}};   // the fists as finally shown,
		mutable FVector OutNow[2] = {FVector::ZeroVector, FVector::ZeroVector};                                                  // last ticks and this
		mutable FVector BoardCWas[2] = {FVector::ZeroVector, FVector::ZeroVector}, BoardCNow = FVector::ZeroVector;   // and its middle
		// the contact solve's own moves of the shield fist (HandFix[0]) and of the board's lower edge (ShieldSwing) as
		// shown: the fight's values filtered (critically damped), for they jump to and fro from tick to tick as the solve
		// pushes and lets go; and the same for the settling's own move and turn of the board (Settle)
		mutable float SettleDt = 0.0f;
		mutable bool bShownInit = false;
		mutable FVector FixShownWas = FVector::ZeroVector, FixShownNow = FVector::ZeroVector, FixVelWas = FVector::ZeroVector, FixVelNow = FVector::ZeroVector;
		mutable FVector Fix1ShownWas = FVector::ZeroVector, Fix1ShownNow = FVector::ZeroVector, Fix1VelWas = FVector::ZeroVector, Fix1VelNow = FVector::ZeroVector;
		mutable float SwingShownWas = 0.0f, SwingShownNow = 0.0f, SwingVelWas = 0.0f, SwingVelNow = 0.0f;
		mutable bool bBoardShownInit = false;
		mutable FVector BoardHandWas = FVector::ZeroVector, BoardHandNow = FVector::ZeroVector, BoardHandVelWas = FVector::ZeroVector, BoardHandVelNow = FVector::ZeroVector;
		mutable FQuat BoardRotWas = FQuat::Identity, BoardRotNow = FQuat::Identity;
		mutable FVector BoardRotVelWas = FVector::ZeroVector, BoardRotVelNow = FVector::ZeroVector;
		mutable FVector HeldCWas = FVector::ZeroVector, HeldCNow = FVector::ZeroVector;   // the board as last shown in his fist
		mutable FQuat HeldQWas = FQuat::Identity, HeldQNow = FQuat::Identity;
		mutable FVector LieCWas = FVector::ZeroVector, LieCNow = FVector::ZeroVector;     // and as last shown lying
		mutable FQuat LieQWas = FQuat::Identity, LieQNow = FQuat::Identity;
		int32 Opp = -1;                            // the other man of the pair
		FVector2D PushVel = FVector2D::ZeroVector; // the stance carried by a shove (cm/s), dying away
		float PushTime = 10.0f;                    // seconds since the last shove
		EBalance Balance = EBalance::Steady;
		float BalanceTime = 0.0f;
		float Unsteady = 0.0f;                     // seconds the centre of mass has been outside the feet
		bool bKnockdown = false;                   // this shove puts him down
		bool bFallCounted = false;
		bool bTurnStep = false;     // a fast turn under way: the lead has pivoted, the rear steps round behind it
		FVector2D TurnRear = FVector2D::ZeroVector;
		FVector2D IntentPrev = FVector2D::ZeroVector;   // the pose's pelvis last tick, for its velocity
		FVector2D IntentVel = FVector2D::ZeroVector;
		mutable FVector GrabPoint = FVector::ZeroVector;   // where the other may take hold of him (Joints)
		float Seed = 0.0f;                         // offsets the idle motion
		FPose Base;                                // the guard
		const FMove* Action = nullptr;             // a move, a cover or a step playing
		float ActionClock = 0.0f;
		FPose Target;                              // this tick, before the springs
		FEase Recoil;                              // a blow received
		FEase Salute;                              // the weapon raised to the emperor (0.25 at attention, 1 raised; StepSalute)
		FEase Appeal;                              // weapon down, a finger raised, on one knee
		FEase Rest;                                // a pause, weapons lowered
		int32 Wounds = 0;
		bool bHasNet = true;
		FVector NetAt = FVector::ZeroVector;       // where the thrown net lies
		FVector NetFrom = FVector::ZeroVector;     // where it left the hand
		float NetOn = 0.0f;                        // seconds left that it hangs over the other
		float NetTime = 0.0f;                      // seconds since it was thrown
		// alive between the blows (Animate, TestOpponent): the weight rocking from foot to foot, the pelvis carried
		// over it, dips in level, the feet resetting in place, his own half steps in and out, the breath after an
		// exchange; and the testing of the other: feints, probes, pressure, and his answers to the other's
		FEase Shift;                               // the weight: -1 all on the rear foot, +1 on the lead
		FEase Sway;                                // the pelvis carried sideways, cm (+ to his right)
		FEase Level;                               // a dip into a lower crouch (cm, -) and the rise out of it
		FEase Advance;                             // his own half step towards the other (cm, + in), on the pair's gap
		FEase Breath;                              // 0..1: blowing hard after an exchange
		float Live = 0.0f;                         // 0..1: how much of that is on (none in the salute, an appeal, a fall)
		float Hop = 0.0f;                          // 0..1: the bounce on the balls of the feet, its height now
		float LiveTimer = 0.0f;                    // the next change of level or of the feet's places
		float ShuffleFront = 0.0f, ShuffleRear = 0.0f;   // cm: the feet set down a little forward or back
		float TestTimer = 2.0f;                    // the next feint or probe
		float AdvanceTime = 0.0f;                  // the half step held this long, then AdvanceNext
		float AdvanceNext = 0.0f;
		float Press = 0.0f;                        // seconds left of crowding the other back behind the shield
		float BreathTime = 0.0f;                   // seconds left of the pause for breath
		const FMove* Answer = nullptr;             // his answer to the other's feint, after his reaction time
		float AnswerIn = 0.0f;
		// on his way to a place (from the line to the pair's part of the arena, and back to the line): a walk or a
		// jog with a cadence of its own (StepStride), upright, facing the way he goes, weapon and shield carried
		float Travel = 0.0f;                       // cm/s: the pace he means to keep (0: not on his way)
		FEase Carry;                               // 0..1: the carried pose over the guard
		bool bStride = false;                      // the feet keep the stride's cycle, not the fighting steps
		float StridePhase = 0.0f;                  // cycles: the left foot lands at whole numbers, the right at halves
		float StrideLift[2] = {0.0f, 0.0f};        // where in its own cycle (0 at its landing) each foot left the ground
		float StrideJog = 1.0f;                    // 0 a walk, 1 a jog
		float StrideSwing = 0.0f;                  // the arms' swing, -1..1: + the right arm forward (with the left foot)
		float StrideEnd = 0.0f;                    // seconds since he came to his place (stepping round into his stance)
		float Settle = 0.0f;                       // 0..1 through the last strides to his place: turning in to the other man, sinking towards his guard
		FEase SpearLow;                            // hoplomachus: 0 the spear on his shoulder (while he turns to go), 1 lowered to the slope
		// the contact solve (SolveContact, applied in Joints): what keeps the two men, their shields and their blades out
		// of each other and out of their own shields, and steers a blow onto its mark
		mutable FVector HandFix[2] = {FVector::ZeroVector, FVector::ZeroVector};   // world offsets of the hands this tick
		FVector AimHand = FVector::ZeroVector;     // the weapon hand where the blow puts its point on the mark
		FVector AimDir = FVector::ForwardVector;   // and the blade's direction there
		float AimW = 0.0f;                         // 0..1: how far the hand is steered to it
		FVector AimMark = FVector::ZeroVector;     // the point on the other (his skin, or his shield's face) the blow is put on
		int32 AimPart = -1;                        // which of the other's parts that is (the contact solve's numbering; 32 and up his shield)
		FEase Jolt;                                // a blow caught on the shield: the board knocked back (cm)
		FVector BeatVec = FVector::ZeroVector;     // a blow that is to land: his shield hand carried off its line (the guard beaten), world cm
		float BeatW = 0.0f;                        // 0..1, with the blow's timing
		FVector JoltDir = FVector::ZeroVector;
		float ShieldSwing = 0.0f;                  // radians: the board's lower edge swung forward, clear of his own knees
		float FallIn = -1.0f;                      // hit hard: seconds until his legs go under him (below 0: none)
		int32 Defeat = -1;                         // EDefeat of the fall under way (from the blow to his standing again; -1: none)
		FVector2D DownOff = FVector2D::ZeroVector; // where he gets up to a knee, off his stance (x forward, y left, cm): his appeal is made there
		// the winner's part in it: the kick into the other's board, the barge into it (seconds since it began; below 0 none)
		float KickClock = -1.0f;
		float BargeClock = -1.0f;
		mutable FVector KickAt = FVector::ZeroVector;   // the kick's mark: the face of the other's board, low (world)
		mutable FVector BoardLow = FVector::ZeroVector, BoardN = FVector::ZeroVector;   // his own board's face, low, and its normal (Joints)
		// his weapon struck out of his hand: its flight from where it left the fist (FlyAt), with a bounce, to where it
		// comes to rest; taken up again as he gets up (WeaponOff until then)
		bool bWeaponOff = false;
		bool bThrowWeapon = false;                 // to leave his hand this tick (LaunchWeapon, from the fist as it is)
		float FlyTime = 0.0f;                      // seconds since it left his hand
		FVector FlyFrom = FVector::ZeroVector, FlyVel = FVector::ZeroVector;
		FQuat FlyQ0 = FQuat::Identity, FlyQ1 = FQuat::Identity;   // its turn as it left the hand and as it lies
		float FlyT1 = 0.65f;
		FEase PickW;                               // 0..1: his right hand gone down to it as he gets up
		FVector PickAt = FVector::ZeroVector;      // (the grip as it lies, world)
		void FlyAt(float T, FVector& Grip, FQuat& Q) const;
		float Hurt = 0.0f;                         // 0..1: the flinch of a wound, dying away
		// the shown pose, eased towards the target
		FEase PelvisZ, Lunge, Front, Rear, Lean, LeftFwd, Head, Kneel, Tilt, Net, Side, Lat, Aside, Toe, Kick;
		FEase3 R, L, Blade;
		FPose Shown;
	};

	enum class EPhase : uint8 { Salute, Approach, Circle, Close, Attack, Break, Appeal, Rest, Over };

	struct FBout
	{
		int32 A = 0, B = 1;                        // figure indices
		EPhase Phase = EPhase::Salute;
		float PhaseTime = 0.0f;
		float PhaseLength = 3.0f;
		int32 Attacker = 0;                        // 0: A, 1: B
		int32 MovesLeft = 0;
		const FMove* Next = nullptr;               // the attacker's move, once chosen
		bool bLanded = false;
		float Orbit = 0.0f;                        // radians: the line from A to B
		float OrbitRate = 0.25f;
		FVector2D Mid = FVector2D::ZeroVector;
		FVector2D Home = FVector2D::ZeroVector;    // the part of the arena the pair fight in
		FVector2D MidGoal = FVector2D::ZeroVector;
		float ApproachSpeed = 140.0f;              // cm/s: their jog from the salute line to their place
		float Pace = 0.0f;                         // cm/s: how fast the planned middle goes there now (it sets off and slows with them)
		float Depart = 0.0f;                       // seconds after the beat that this pair turn to go (the pairs do not all leave at once)
		float Beat = 0.0f;                         // seconds both stand at attention, the weapons down, before that (after a salute)
		float AtEase = 0.0f;                       // seconds both have stood at attention since the call
		bool bGone = false;                        // they have turned to go
		float Far = 0.0f;                          // cm: how far their place was when they set off
		float Arc = -1.0f;                         // radians through the quarter turn that ends their way (below 0: not yet turning in)
		FVector2D ArcDir = FVector2D::ZeroVector;  // the way they were going as they began to turn in
		float ArcGap = 0.0f;                       // cm: how far apart they were then
		float MidTimer = 0.0f;
		float Gap = 200.0f;
		float GapGoal = 200.0f;
		float Range = 200.0f;                      // their distance while circling
		float SinceRest = 0.0f;
		bool bForceHit = false;
		int32 Clashes = 0;                         // this bout's share of the arena's counts (the sound)
		int32 Hits = 0;
		float ForcePush = 1.0f;                    // GhostMH tests: the next contact this much harder
		float GapTimer = 0.0f;                     // the next half step in or out of the pair's range while circling
		float Burst = 0.0f;                        // rad/s: a quick circling step to take the angle, dying away
		EPhase Was = EPhase::Salute;               // the phase last tick (a breath after each exchange)
		FRandomStream Rand;
		bool bWillHit = false;                     // this blow is to land (decided as the exchange starts: the defender's cover is beaten)
		float Need = 0.0f;                         // a landing blow: how much further his hand must reach the mark (cm; AimBlow)
		const FMove* IntentFor = nullptr;          // the move bWillHit was decided for (decided as he starts to close in)
		bool bDecisive = false;                    // and to bring him down
		float GiveGround = 0.0f;                   // seconds left of the defender giving ground under a blow
		FVector2D GiveDir = FVector2D::ZeroVector;
		float Clear = 1e9f;                        // the nearest the two men came this tick (cm, below 0: through), for the log
		float Short = 0.0f;                        // cm: how much nearer the attacker must be for his blow to reach its mark
		float Judge = -1.0f;                       // seconds until the blow that has arrived is judged (hit, caught, short)
		float BladeGap = 1e9f;                     // the nearest the blade came to its mark (or the shield) since Impact
		float ShieldGap = 1e9f;
		bool bMarkSeen = false;                    // the mark was open to the blade (not behind his shield) as it arrived
		int32 Downs = 0;                           // how many times a man of the pair has been brought down (the defeat's type)
		int32 LastDown = -1;                       // which of the pair (0: A, 1: B) was brought down last (the film's next cue his)
	};
	EDefeat ChooseDefeat(const FBout& B, const FFigure& Att, const FFigure& Def) const;
	/** The defeat begun: the winner's kick or barge (bWinner), the loser's weapon struck from his hand. */
	void BeginDefeat(FFigure& Att, FFigure& Def, EDefeat D, bool bWinner = true);
	void LaunchWeapon(FFigure& F) const;
	static bool HasSword(EKind K) { return K == EKind::Murmillo || K == EKind::Thraex || K == EKind::Secutor || K == EKind::Provocator; }
	const FMove& DefeatMove(const FFigure& F, int32 Part) const;
	void ResetFights();
	void SolveContact(FBout& B, float Dt);
	void AimBlow(FBout& B, FFigure& Att, FFigure& Def, float Dt);
	void Wound(FBout& B, FFigure& Att, FFigure& Def, bool bDecisive);

	void BuildMoves();
	void SpawnFigure(int32 Index, EKind Kind, int32 Bout, const FVector2D& Pos, float Yaw);
	void DirectBout(FBout& B, float Dt);
	void StartAttack(FBout& B);
	void TestOpponent(FBout& B, FFigure& F, FFigure& O, float Dt);
	void Play(FFigure& F, const FMove* M) const;
	void Land(FBout& B, FFigure& Att, FFigure& Def);
	const FMove* Cover(EKind Kind, int32 Line, FRandomStream& Rand) const;
	void Animate(FFigure& F, float Dt) const;
	void Move(FFigure& F, float Dt) const;
	void StepFeet(FFigure& F, float Dt) const;
	void StepFeetOld(FFigure& F, float Dt) const;
	void StepStride(FFigure& F, float Dt) const;
	void PlanStep(FFigure& F, int32 s, const FVector2D Home[2], const float HomeYaw[2], bool bDrag) const;
	void MoveBody(FFigure& F, float Dt) const;
	FStance StanceOf(EKind Kind) const;
	void Joints(const FFigure& F, FSkel& S) const;
	/** What is shown and logged of a man once his joints are placed: his shield off his own body, his weapon stopped at
	 * the other man's surface. Read only from the figures as they stand; the fight's course does not see it. */
	void Settle(const FFigure& F, FSkel& S, bool bAgainstOther = true) const;
	void Build(const FFigure& F, TArray<FPrim>& Out) const;
	void PlaceQuad(FFigure& F, const TArray<FPrim>& Prims, const FVector& Camera, const FVector& CameraForward) const;
	FPose GuardOf(EKind Kind) const;
	FVector World(const FFigure& F, const FVector& Local) const;

	TArray<FFigure> Figures;
	TArray<FBout> Bouts;
	mutable TArray<uint32> FightKeys;      // per bout (GetFightKey)
	void AddFightKey(int32 Bout, const FString& What) const;
	TMap<EKind, TArray<FMove>> Attacks;
	TMap<EKind, TArray<FMove>> Covers;              // 0 high, 1 middle, 2 low, 3 step back
	TMap<EKind, TArray<FMove>> Reacts;              // 0 stagger, 1 fall, 2 rise, 3 rise to a knee, 4 stand over; then DefeatMoves
	TMap<EKind, TArray<FVector2D>> DefeatKneel;     // per EDefeat: where he gets up to a knee off his stance (FFigure::DownOff)
	TMap<EKind, TArray<FMove>> Tests;               // feints, probes and pressure between the exchanges (by weight)
	TMap<EKind, TArray<FMove>> Answers;             // 0 flinch, 1 re-guard, 2 slip left, 3 slip right
	void Shove(FFigure& F, const FVector2D& Dir, float Speed, bool bDown) const;
	void UpdateBalance(FFigure& F, float Dt) const;
	bool IsHeavy(EKind K) const { return K == EKind::Murmillo || K == EKind::Secutor || K == EKind::Provocator; }
	TArray<TWeakObjectPtr<AActor>> Spawned;

	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> PrimTexture;
	UPROPERTY()
	TObjectPtr<AColosseumCrowd> Crowd;
	/** The figures' bodies (AGhostGladiator), one per figure, or none with -ColosseumGhostBodies=0 (the mist alone). */
	UPROPERTY()
	TArray<TObjectPtr<AGhostGladiator>> Bodies;
	void SpawnBodies();

	bool bSaluting = false;
	// the walk-through's loop (StartProgramme): off in the film and the bench, which direct the arena themselves
	enum class EProgramme : uint8 { Off, ToLine, Greeting, Saluted, Fights, Ending };
	EProgramme Programme = EProgramme::Off;
	float ProgrammeTime = 0.0f;
	float FightLength = 240.0f;
	bool bHoldProgramme = false;
	void TickProgramme(float Dt);
	bool bSaluteRaised = false;
	// the salute's times (Clock): the weapons up, StartBout's call to bring them down, the end of the shout (-1: none)
	float RaisedAt = -1.0f;
	float LowerAt = -1.0f;
	float LoweredAt = -1.0f;   // when the weapons were called down (each man follows within 0.2 s: SaluteUp)
	bool SaluteUp(const FFigure& F) const;
	float VoicesEnd = -1.0f;
	bool bPumped = false;      // the crowd has roared back
	int32 SaluteRoars = 0;
	bool bHush = false;
	float HushAt = -1.0f;
	float RoarHold = -1.0f;    // (Clock) the salute's roar held at its height until then
	TArray<float> Beats;        // the pumps (Clock), BeatsPerPair for each bout in turn; none: one, a second after the raise
	int32 BeatsPerPair = 0;
	float PumpOf(const FFigure& F) const;
	float RoarTime() const;
	void StepSalute(FFigure& F, float Dt) const;
	float Clock = 0.0f;
	float SolveTime = 0.0f;   // ms a tick the contact solve takes (a running mean)
	float Excitement = 0.15f;
	float WaveAngle = 0.0f;
	float WaveStrength = 0.0f;
	int32 Clashes = 0;
	int32 Hits = 0;

	bool bShown = false;
	TArray<bool> MistOn;   // per figure
public:
	/** GhostMH: the old footwork (feet chasing the stance's middle), for comparison. */
	bool bOldFeet = false;
private:
	bool bReady = false;
};
