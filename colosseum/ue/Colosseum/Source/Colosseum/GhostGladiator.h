// A MetaHuman body that fights exactly as one of the arena's mist figures does (tried first in the GhostMH test project).
//
// The arena poses each figure every tick from a few joints of its own (AColosseumArena::FSkel: pelvis, the spine's
// lean and the shoulders' turn, the head's bow, hands and feet by two-bone IK). This actor reads those joints after
// the arena has ticked and drives a UPoseableMeshComponent with them:
//   - the pelvis is put so the midpoint of the MetaHuman's hip joints sits on the figure's pelvis point, turned to
//     the figure's hips and tipped a third of the way into the lean;
//   - spine_01..05 turn step by step from the pelvis's frame to the chest's (the figure's spine axis and the line
//     of its shoulders), neck_01, neck_02 and head on to the head's bow;
//   - arms and legs are solved again by two-bone IK with the MetaHuman's own bone lengths, to the figure's hands
//     (the fist, not the wrist, put on the figure's hand) and ankles, with the figure's own pole vectors; each bone
//     is turned from its reference direction to its new one, its roll set by the bend plane;
//   - hands close into fists; the weapon hand turns so the blade leaves the fist on the thumb side;
//   - feet stay level, turned with the figure's toes; the right foot points down when he kneels.
// Everything else (twist and corrective bones, the face's joints) keeps its reference pose relative to its parent.
// The body is scaled so its leg (hip to ankle) is as long as the figure's (87 cm), so feet and hands land exactly
// where the capsules' do; the weapon and shield are placed in the world from the figure's own frames, the helmet,
// greaves, manica and belt ride on bones.

#pragma once

#include "CoreMinimal.h"
#include "ColosseumArena.h"
#include "GameFramework/Actor.h"
#include "GhostGladiator.generated.h"

class UMaterialInstanceDynamic;
class UMaterialInterface;
class UPoseableMeshComponent;
class UPrimitiveComponent;
class USkeletalMesh;
class UStaticMesh;
class UStaticMeshComponent;
class UGladiatorPhysRig;

UCLASS()
class COLOSSEUM_API AGhostGladiator : public AActor
{
	GENERATED_BODY()

public:
	AGhostGladiator();

	virtual void Tick(float DeltaSeconds) override;

	/** Follow figure Index of the arena with this body. */
	bool Init(AColosseumArena* InArena, int32 InIndex, USkeletalMesh* Mesh);
	/** A rigid piece of kit modelled round the body in its reference pose (mesh space, cm), carried by a bone. */
	UStaticMeshComponent* AddKit(UStaticMesh* Mesh, FName Bone, const FTransform& Placement = FTransform::Identity);
	/** The kit of a type (reference/fighting.md; kit_more/README.md): worn pieces, weapon, shield, the
	 * hoplomachus's dagger, the retiarius's net. Meshes from Folder (a "...2" smooth remake preferred). */
	bool Dress(AColosseumArena::EKind Kind, const FString& Folder = TEXT("/Game/Kit"));
	/** The weapon (grip at the origin, blade along +X, the edge along +Y: towards the fingers) and the shield (its
	 * middle at the origin, the face towards +X, its right +Y, its top +Z), modelled in the world's cm. */
	UStaticMeshComponent* SetWeapon(UStaticMesh* Mesh, bool bCurved);
	UStaticMeshComponent* SetShield(UStaticMesh* Mesh);
	/** Materials: the body's, the kit's (helmet, greaves...) on every slot. */
	void SetMaterials(UMaterialInterface* BodyMaterial, UMaterialInterface* KitMaterial);
	/** For fitting the kit: the reference pose, stood at the figure's place. */
	void SetRefPose(bool bIn) { bRefPose = bIn; }
	/** Forget the last pose (the hands' last turn, the fingers' roll): the arena has started its fights afresh. */
	void ResetMotion() { bHavePrev = false; ShieldTilt = 0.0f; ShaftSign[0] = ShaftSign[1] = 1.0f; }
	void SetShown(bool bShown);
	/** Custom depth and stencil for the "front surface only" translucency (the stencil tells the figures apart). */
	void SetCustomDepth(bool bOn, int32 Stencil);
	/** The living man (the default look; the ghost's is SetMaterials + SetCustomDepth): skin, eyes and the kit's own
	 * materials as built by ue/scripts/gladiator_look.py, shadows cast and received, and what differs from man to
	 * man by Seed (the figure's index): skin tone, build, body hair, beard, scars, sweat, the shield's painting,
	 * the loincloth's and the plume's dye, a tinned helmet. Call after Dress. */
	void SetLook(AColosseumArena::EKind Kind, int32 Seed);

	TArray<UPrimitiveComponent*> GetPrimitives() const;
	UPoseableMeshComponent* GetBody() const { return Body; }
	/** Mesh cm per world cm. */
	float GetScale() const { return K; }
	/** Measurements of the fit, once a second into the log: how far the fists and ankles are from the figure's. */
	FString FitReport() const { return LastFit; }
	/** A bone's world transform this tick (for the motion trace). */
	FTransform BoneWorld(FName BoneName) const;

	/** the pose as the physics rig left it, drawn after the physics step (UGladiatorPhysRig). */
	void PhysPost(float DeltaSeconds);

private:
	void Solve(const AColosseumArena::FSkel& S);
	/** The bones (CS) onto the mesh, and the kit and hair that ride on them (the end of Solve). */
	void WritePose();
	/** The joints moved onto the bones as pose S has just been solved (Solve(S)): where the physics rig's bodies go. */
	void DrawnJoints(const AColosseumArena::FSkel& S, AColosseumArena::FSkel& D) const;
	/** The physics body that carries bone i (UGladiatorPhysRig::EBody), or -1: it keeps its place on its parent. */
	int32 BodyOfBone(int32 i) const;
	/** the shield hand and the board of the target eased through their fastest moves, before
	 * physics (a critically damped follow of the arena's own motion, its velocity fed forward, so it does not lag a
	 * steady move: only the sharpest changes of speed are spread over a few ticks). -ColosseumPhysSmooth=<Hz>, 4 by
	 * default, 0 for none; -ColosseumPhysSmoothFF= the share of the velocity fed forward, 0.6. */
	void SmoothTarget(AColosseumArena::FSkel& S, float Dt);
	// the target as solved (bones, the component's place, the weapon's and the shield's), which the bodies' moves apply to
	TArray<FTransform> PhysCS;
	FTransform PhysC2W, PhysShieldT, PhysWeaponT;
	bool bSmoothHave = false;
	FVector SmoothRawP = FVector::ZeroVector, SmoothP = FVector::ZeroVector, SmoothV = FVector::ZeroVector;
	FQuat SmoothRawQ = FQuat::Identity, SmoothQ = FQuat::Identity;
	FVector SmoothW = FVector::ZeroVector;
	// while he falls and lies the rig's joints stay where they were on the bodies, and so does what is drawn: each
	// bone kept where it was on its body (and on its parent's body, for the gap logged) when he went down, and following
	// back to the live pose as he rises, exactly as the joints follow back (critically damped, 2 Hz; DownVel its rate)
	TArray<FTransform> DownRel, DownRelP;
	TArray<FVector> DownVel, DownVelP;
	/** -ColosseumRunLog: the bones as drawn (BodyLog). */
	void LogBody();
	UPROPERTY()
	TObjectPtr<UGladiatorPhysRig> PhysRig;
	bool bPhys = false;               // drawn through the physics rig: the drawn kit is where its bodies are
	int32 Bone(const TCHAR* Name) const;

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UPoseableMeshComponent> Body;
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Weapon;
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Shield;
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> Dagger;      // in the shield hand (hoplomachus)
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> NetHeld;     // retiarius, before the cast
	UPROPERTY()
	TObjectPtr<UStaticMeshComponent> NetThrown;
	AColosseumArena::EKind KitKind = AColosseumArena::EKind::Murmillo;
	UStaticMeshComponent* MakePart(UStaticMesh* Mesh);
	UPROPERTY()
	TArray<TObjectPtr<UStaticMeshComponent>> KitParts;
	TArray<int32> KitBones;
	TArray<FTransform> KitOffsets;
	// The man's build (SetLook): each bone of trunk, arms and legs scaled across its length (Girth: the scale in the
	// bone's own axes, 1 along it), so chest, arms and legs are a few per cent fuller or leaner while joints, bone
	// lengths, hands, feet and head stay where the pose puts them; a piece of kit takes its bone's scale whole
	// (KitGirth), since a rigid piece cannot be scaled across a bone that is not along one of its own axes.
	TArray<FVector> Girth;
	TArray<float> KitGirth;
	void SetBuild(float Trunk, float Arms, float Legs);
	UPROPERTY()
	TArray<TObjectPtr<UMaterialInstanceDynamic>> LookMaterials;
	/** The bare head's hair, beard growth and brows: grooms (strands) modelled in the body's mesh space and carried
	 * on the head bone as a helmet is; the face does not move, so they need no binding to the skin. */
	UPROPERTY()
	TArray<TObjectPtr<USceneComponent>> HeadHair;
	void AddHeadHair(const TCHAR* GroomPath, float StrandWidth);
	bool bHairLogged = false;
	/** (Unused since 2026-12-16: the arena's contact solve now swings the board's lower edge off his knees, and the
	 * shield is drawn in the arena's frame, its grip bar in the drawn left fist.) */
	float ShieldTilt = 0.0f;
	/** A shaft through the fist (the spear, the trident) may leave it either way: +1 the point on the thumb's side,
	 * -1 on the little finger's, whichever keeps the wrist nearer straight (kept until the other is clearly better). */
	float ShaftSign[2] = {1.0f, 1.0f};
	float LastDelta = 0.0f;
	/** Sand kicked up (only with -ColosseumSandPuffs; unproven, see SetLook): a few soft discs a man, turned to the
	 * camera, one let go where a foot lands at a run and two where he falls; each swells, rises a little and fades. */
	UPROPERTY()
	TArray<TObjectPtr<UStaticMeshComponent>> PuffQuads;
	TArray<float> PuffAge, PuffLife, PuffSize;
	TArray<FVector> PuffAt;
	bool bWasPlanted[2] = {true, true};
	int32 WasBalance = 0;
	FVector WasPelvis = FVector::ZeroVector;
	void Puff(const FVector& At, float Size, float Life);
	void TickPuffs(float DeltaSeconds, const AColosseumArena::FSkel& S);

	TWeakObjectPtr<AColosseumArena> Arena;
	int32 Index = 0;
	bool bCurvedWeapon = false;
	FVector BladeFixV = FVector::ZeroVector, BladeFixVel = FVector::ZeroVector;   // the drawn blade's turn off his own board (Solve)
	bool bRefPose = false;

	// the reference skeleton
	TArray<FTransform> RefLocal, RefCS, FistLocal;
	TArray<int32> Parent;
	TArray<uint8> Role;
	TArray<FTransform> CS;           // this tick, component space
	FVector MeshFwd = FVector::ForwardVector, MeshRight = FVector::RightVector;
	FQuat RefTorso = FQuat::Identity;
	float K = 1.0f;

	struct FChain { int32 A = INDEX_NONE, B = INDEX_NONE, C = INDEX_NONE; float L1 = 0, L2 = 0; };
	FChain Arm[2], Leg[2];
	int32 Pelvis = INDEX_NONE, Spine[5], Neck[2], Head = INDEX_NONE, Clav[2], Ball[2];
	FVector HipMidOffset = FVector::ZeroVector;      // the hips' midpoint from the pelvis bone, reference pose
	FVector FistLocalPos[2];                          // the fist's middle in the hand bone's frame
	FVector RefFinger[2], RefThumb[2];                // the hand's reference axes (component space)
	FTransform ComponentToWorld;
	FString LastFit;
	// the roll of each limb and fist last tick: where the pole lines up with the limb (or the blade with the forearm)
	// the roll is undefined, and the last one is kept instead of letting it flip
	FVector PrevSide[2][2];          // [arm 0, leg 1][side]
	FVector PrevFingers[2];
	bool bHavePrev = false;
	FVector RefToe[2], RefBallRel[2], RefHeelRel[2];
	float BallHeight[2] = {0.0f, 0.0f};
	FQuat FootQ[2], FootLevel[2];
	FQuat PrevHandQ[2];
	/** A fist that holds no grip: the net fighter's right while his trident is in the left alone (the net, bunched in
	 * it, is drawn at the fist however it is turned), or a shield hand whose board is laid down. */
	static bool EmptyFist(const AColosseumArena::FSkel& S, int32 s);
	float EmptyW[2] = {0.0f, 0.0f};
	/** The forearms' twist bones and how far along the forearm each lies (elbow 0, wrist 1). */
	TArray<TPair<int32, float>> ForeTwist[2];
	/** The wrist's turn about the forearm's line, shared out along the forearm's twist bones (WritePose). */
	void TwistForearms();
	float WristTwist(const TArray<FTransform>& X, int32 s) const;
	float ElbowTwist(const TArray<FTransform>& X, int32 s) const;          // how far each fist has turned from its grip to the empty fist's pose
	/** The empty fist's turn about the forearm's line off the bind pose, degrees: thumb up (the hands that hold a grip
	 * are drawn about this, -90 their median). */
	static constexpr float NeutralTwist = -90.0f;
	/** The figure's pose this tick (for the motion trace). */
	AColosseumArena::FSkel LastSkel;
public:
	const AColosseumArena::FSkel& GetLastSkel() const { return LastSkel; }
	void SetTurnLimit(float Deg) { TurnLimit = Deg; }
private:
	/** Largest turn of a fist, or of an arm's bend plane, in one tick (degrees; 0: no limit). */
	float TurnLimit = 16.0f;
	float FitClock = 0.0f;
};
