// The bout in the arena, as ghosts of mist: a murmillo (large curved shield, short sword, fish-crested
// helmet, one greave) against a thraex (small square shield, curved sica, griffin-crested helmet, high
// greaves on both legs), and the referee (summa rudis: a tunic and a long staff).
//
// A figure is not a mesh. Each tick the arena poses it from a few joints of its own (no skeleton
// asset): the pelvis over the feet, the spine leaning into the fight, the arms and legs by two-bone
// IK; each foot stays where it was set down until the body has moved off it, then steps. Round the
// joints it lays tapered capsules (body, kit, weapons) that go into a small float texture, three rows
// per figure, which /Game/Runtime/M_GhostMist marches as a volume of mist (material_lib.build_ghost_mist,
// the Pantheon's ghosts) on a camera-facing quad per figure.
//
// A director runs the bout, the same on every run: the pair circle, one attacks with one to three
// blows, the other blocks and gives ground, now and then a blow lands; then the referee steps between
// them with his staff and parts them. Blows and hits raise the crowd's excitement, and a hit sends a
// wave of cheering round the cavea (AColosseumCrowd::SetMood).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumArena.generated.h"

class AColosseumCrowd;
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

	void SetCrowd(AColosseumCrowd* InCrowd) { Crowd = InCrowd; }
	void SetShown(bool bInShown);

	/** Where the bout is (the pair's midpoint, world cm). */
	FVector GetFightCentre() const { return FVector(Mid, 0.0); }

	/** For the film (AColosseumGameMode): the pair stand before the emperor's box, swords down or raised in
	 * salute, until StartBout; then the bout runs as it always does. */
	void HoldSalute();
	void SetSaluteRaised(bool bRaised);
	void StartBout();
	/** The next exchange starts now, and its first blow lands. */
	void ForceHit();
	/** What the sound needs: the crowd's mood, and how many blows have been caught on a shield or have landed. */
	float GetExcitement() const { return Excitement; }
	float GetWaveStrength() const { return WaveStrength; }
	int32 GetClashes() const { return Clashes; }
	int32 GetHits() const { return Hits; }

protected:
	virtual void BeginPlay() override;

private:
	struct FPrim
	{
		FVector A, B;
		float RA, RB;
	};

	/** A pose weight that eases towards its target (critically damped). */
	struct FEase
	{
		float Value = 0.0f;
		float Velocity = 0.0f;
		float Target = 0.0f;
		void Step(float Dt, float SmoothTime);
	};

	struct FFoot
	{
		FVector2D Pos = FVector2D::ZeroVector;
		FVector2D From = FVector2D::ZeroVector;
		FVector2D To = FVector2D::ZeroVector;
		float U = 1.0f;       // through the step; 1 on the ground
		float Lift = 0.0f;
	};

	enum class ERole : uint8 { Murmillo, Thraex, Referee };

	struct FFigure
	{
		ERole Role = ERole::Murmillo;
		TWeakObjectPtr<AStaticMeshActor> Quad;
		TWeakObjectPtr<UMaterialInstanceDynamic> Mist;
		FVector2D Pos = FVector2D::ZeroVector;     // cm, on the arena floor
		FVector2D Vel = FVector2D::ZeroVector;
		float Yaw = 0.0f;                          // degrees
		FVector2D Goal = FVector2D::ZeroVector;
		float GoalYaw = 0.0f;
		float MaxSpeed = 120.0f;
		FFoot Feet[2];                             // left, right
		float SinceStep = 0.0f;
		bool bFeetKnown = false;
		FEase Crouch, Lean, Strike, Block, Recoil, Raise;
		float StrikeClock = -1.0f;                 // seconds into a blow, or -1
	};

	enum class EPhase : uint8 { Circle, Close, Blows, Break, Salute };

	void SpawnFigure(ERole Role, const FVector2D& Pos);
	void Direct(float Dt);
	void Move(FFigure& F, float Dt) const;
	void StepFeet(FFigure& F, float Dt) const;
	void Build(const FFigure& F, TArray<FPrim>& Out) const;
	void PlaceQuad(FFigure& F, const TArray<FPrim>& Prims, const FVector& Camera, const FVector& CameraForward) const;
	void StartBlow(int32 Attacker);

	TArray<FFigure> Figures;   // 0 murmillo, 1 thraex, 2 referee
	TArray<TWeakObjectPtr<AActor>> Spawned;

	UPROPERTY(Transient)
	TObjectPtr<UTexture2D> PrimTexture;
	UPROPERTY()
	TObjectPtr<AColosseumCrowd> Crowd;

	FRandomStream Rand;
	EPhase Phase = EPhase::Circle;
	float PhaseTime = 0.0f;
	float PhaseLength = 4.0f;
	int32 Attacker = 0;
	int32 BlowsLeft = 0;
	float NextBlow = 0.0f;
	float Orbit = 0.0f;           // radians: the line between the pair
	float OrbitRate = 0.25f;
	FVector2D Mid = FVector2D::ZeroVector;
	FVector2D MidGoal = FVector2D::ZeroVector;
	float MidTimer = 0.0f;
	float Gap = 260.0f;           // between the pair, cm
	int32 RefereeSide = 1;

	float Excitement = 0.15f;
	float WaveAngle = 0.0f;
	float WaveStrength = 0.0f;

	int32 Clashes = 0;
	int32 Hits = 0;
	bool bSaluteRaised = false;
	bool bForceHit = false;
	TWeakObjectPtr<AStaticMeshActor> Emperor;

	float LastTime = -1.0f;
	bool bShown = false;
	bool bReady = false;
};
