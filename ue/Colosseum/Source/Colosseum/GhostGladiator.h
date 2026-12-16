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

class UMaterialInterface;
class UPoseableMeshComponent;
class UPrimitiveComponent;
class USkeletalMesh;
class UStaticMesh;
class UStaticMeshComponent;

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
	void SetShown(bool bShown);
	/** Custom depth and stencil for the "front surface only" translucency (the stencil tells the figures apart). */
	void SetCustomDepth(bool bOn, int32 Stencil);

	TArray<UPrimitiveComponent*> GetPrimitives() const;
	UPoseableMeshComponent* GetBody() const { return Body; }
	/** Mesh cm per world cm. */
	float GetScale() const { return K; }
	/** Measurements of the fit, once a second into the log: how far the fists and ankles are from the figure's. */
	FString FitReport() const { return LastFit; }
	/** A bone's world transform this tick (for the motion trace). */
	FTransform BoneWorld(FName BoneName) const;

private:
	void Solve(const AColosseumArena::FSkel& S);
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

	TWeakObjectPtr<AColosseumArena> Arena;
	int32 Index = 0;
	bool bCurvedWeapon = false;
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
