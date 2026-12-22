// A looping baked liquid simulation (a Geometry Cache) that only the desktop app carries: the Wasm cook leaves the actor
// out of the level, and with it the cache (the cooker follows only what the saved level still imports).
#pragma once

#include "CoreMinimal.h"
#include "GeometryCacheActor.h"

#include "ColosseumDesktopWater.generated.h"

UCLASS()
class COLOSSEUM_API AColosseumDesktopWater : public AGeometryCacheActor
{
	GENERATED_BODY()

public:
	AColosseumDesktopWater();

	// what this water replaces in the desktop app (the web's simpler falls): the actors showing this mesh are hidden
	// when play starts, or as soon as their level has streamed in
	UPROPERTY(EditAnywhere, Category = "Colosseum")
	TObjectPtr<UStaticMesh> HideMesh;

	// at or above 0: instead of hiding the HideMesh actors, set this custom primitive data float of theirs to 1 (their
	// material then drops only the part this water replaces: the Meta Sudans's falls and veil, not its spouts and mist)
	UPROPERTY(EditAnywhere, Category = "Colosseum")
	int32 HideMeshDataIndex = -1;

	// distance switch (cm). 0: the HideMesh actors are hidden outright. Above 0: they stay, drawn only beyond this
	// distance (MinDrawDistance), and the NearActors' primitives (a live Niagara fountain) are drawn only within it
	UPROPERTY(EditAnywhere, Category = "Colosseum", meta = (ClampMin = "0"))
	float SwitchDistance = 0.f;

	UPROPERTY(EditAnywhere, Category = "Colosseum")
	TArray<TObjectPtr<AActor>> NearActors;

	// also stop the NearActors' simulations (Deactivate) while the camera is beyond the switch distance, so the far
	// band pays nothing for them; they restart on the way back in
	UPROPERTY(EditAnywhere, Category = "Colosseum")
	bool bDeactivateNearBeyond = true;

	// The live form of this wedge (the near band): a Niagara FLIP system made at play, attached to the wedge, run only
	// while the camera is within LiveDistance of the wedge and the wedge faces it (not behind the fountain's drum).
	// The cache stays the far form: its material's "Hold" parameter keeps it drawn while the live fall fills (FillTime)
	// and fades it out over FadeTime once the fall is full; both materials also cross-fade by distance (fountain.py), so
	// walking out the live fall has faded before it stops. Held as a property, the system cooks only with this actor.
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	TObjectPtr<class UNiagaraSystem> LiveSystem;

	// the system's place on the wedge (cm, actor space) and its yaw relative to the wedge (the grid's x points outward)
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	FVector LiveOffset = FVector(0.0, 0.0, -12.0);

	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	float LiveYaw = 90.f;

	// the FLIP grid's size (cm): out from the drip edge, along it, up from the pool
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	FVector LiveExtents = FVector(80.0, 195.0, 450.0);

	// on within this distance of the wedge (cm), off beyond it plus LiveHysteresis
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float LiveDistance = 2500.f;

	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float LiveHysteresis = 100.f;

	// the wedge's distance from the fountain's axis (cm); the actor's +Y points outward from the axis
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	float AxisRadius = 490.f;

	// the wedge counts as facing the camera when the cosine of its angle round the axis from the camera exceeds
	// AxisRadius / distance (the drum's horizon) minus this margin
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	float FacingMargin = 0.25f;

	// seconds from the live fall's start until it is full (the cache is held until then), and of the fade after it
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float FillTime = 2.f;

	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0.01"))
	float FadeTime = 0.6f;

	// at most this many wedges live at once (0: no limit): of those that want to be live, the ones facing the camera
	// most squarely (-FountainMaxLive=<n> overrides)
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	int32 MaxLive = 0;

	// the live fall simulates only while its wedge is on screen: once the wedge's fall (a box round it, ViewMargin cm larger)
	// has been out of the camera's view for this long, the live system is paused where it is and goes on from there when
	// the wedge comes back into view; a wedge that is not live starts only when in view (-FountainSeen=0: by distance and
	// side only, the old way). The side test (the drum's horizon, WantLive) already leaves out the wedges behind the drum.
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float UnseenPause = 0.25f;

	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float ViewMargin = 60.f;

	// other live systems to compare (-FountainSystem=<1..n> picks one in place of LiveSystem; cooked with this actor)
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	TArray<TObjectPtr<class UNiagaraSystem>> LiveVariants;

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaSeconds) override;

#if WITH_EDITOR
	virtual bool NeedsLoadForTargetPlatform(const ITargetPlatform* TargetPlatform) const override;
#endif

private:
	bool HideReplaced();
	void UpdateNear();
	void StartLive();
	void UpdateLive(float DeltaSeconds);
	bool WantLive(const FVector& Eye, double* Facing = nullptr) const;
	bool Selected(const FVector& Eye, double Facing) const;
	void StopLive(const TCHAR* Why);
	bool InView(const class APlayerCameraManager* Camera) const;
	void PauseLive(bool bPause);
	void UpdateCacheTick();
	static bool LogStatus(float DeltaSeconds);
	void SetHold(float Value);
	void Note(const TCHAR* What) const;
	float Waited = 0.f;
	bool bHideDone = false;
	int32 NearState = -1; // -1 unknown, 0 beyond, 1 within

	UPROPERTY(Transient)
	TObjectPtr<class UNiagaraComponent> Live;

	UPROPERTY(Transient)
	TArray<TObjectPtr<class UMaterialInstanceDynamic>> HoldMaterials;

	enum class ELive : uint8 { Off, Filling, On, Leaving };
	ELive LiveState = ELive::Off;
	float LiveClock = 0.f;
	float Hold = 1.f;
	bool bLog = false;
	bool bLevelShown = true;
	bool bCacheTicking = true;
	bool bFreeze = true;
	bool bSeenGate = true;      // -FountainSeen=0: the live falls run whether or not they are on screen (the old way)
	bool bLivePaused = false;
	double LastInView = -1.0e9;
	float FarHz = 0.f;          // -FountainFarHz=<hz>: beyond the live band the cache advances only this often (0: every frame)
	float CacheInterval = 0.f;
	float CacheCheck = 0.f;
};
