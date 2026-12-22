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

	// at or above 0: the HideMesh actors also get this custom primitive data float set to 1 ("Mac": their material then
	// drops the dithered mist band where the falls land, which the SplashSystem replaces)
	UPROPERTY(EditAnywhere, Category = "Colosseum")
	int32 MacDataIndex = -1;

	// the pool's mesh: its actors get custom primitive data PoolDataIndex set to 1 ("Mac": the pool's material draws the
	// churned foam line where the sheets land, the waves running out from it and the sheets mirrored, in place of the
	// web's rings from the threads)
	UPROPERTY(EditAnywhere, Category = "Colosseum")
	TObjectPtr<UStaticMesh> PoolMesh;

	UPROPERTY(EditAnywhere, Category = "Colosseum")
	int32 PoolDataIndex = 0;

	// the splash where the falls land (drops thrown up and falling back, low mist): Niagara systems made at play on the
	// fountain's axis (AxisRadius in from this wedge), run while the camera is within SplashDistance (cm) and the pool is
	// in view; set on one wedge only (fount37). -FountainSplash=0 leaves them out.
	UPROPERTY(EditAnywhere, Category = "Colosseum|Splash")
	TArray<TObjectPtr<class UNiagaraSystem>> SplashSystems;

	UPROPERTY(EditAnywhere, Category = "Colosseum|Splash", meta = (ClampMin = "0"))
	float SplashDistance = 4000.f;

	// the pool's surface where the sheets strike it, denser than the pool's so its material can move it (BuildRingMesh);
	// laid RingLift cm over the pool at the axis, with the splash (fount37)
	UPROPERTY(EditAnywhere, Category = "Colosseum|Splash")
	TObjectPtr<UStaticMesh> RingMesh;

	UPROPERTY(EditAnywhere, Category = "Colosseum|Splash")
	float RingLift = 0.3f;

	UFUNCTION(BlueprintCallable, Category = "Colosseum|Splash")
	static bool BuildRingMesh(const FString& Path, UMaterialInterface* Material, float Inner, float Outer, int32 Rings, int32 Segments, float Rin, float Rout);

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

	// where the baked cache's material starts to show behind a full live or replayed fall (cm from the camera; the
	// first value of fountain.py's LIVE_FADE). While the whole wedge is nearer than this, the cache shows nothing and
	// is not decoded.
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float CacheFadeStart = 2000.f;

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

	// at most this many wedges live at once (0: no limit): of those that want to be live, the ones nearest the middle
	// of the view (-FountainMaxLive=<n> overrides; -FountainPick=facing: the ones facing the camera most squarely)
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	int32 MaxLive = 0;

	// the live falls' simulation rate (Hz, 0: every frame). Above it, the live wedges take turns: with a frame rate f,
	// round(f / SimHz) groups, each simulated on its own frame with that many frames' time (time dilation), so each
	// fall moves on at about SimHz and the frame pays for a share of them only (-FountainSimHz=<hz> overrides)
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float SimHz = 0.f;

	// the live fall's own fade (custom primitive data LiveHideIndex of the Niagara component, read by M_FlipWater as
	// "LiveHide": 0 shown, 1 gone), run against the cache's Hold so that a wedge handing over looks like a cross-fade
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	int32 LiveHideIndex = -1;

	// the live fall simulates only while its wedge is on screen: once the wedge's fall (a box round it, ViewMargin cm larger)
	// has been out of the camera's view for this long, the live system is paused where it is and goes on from there when
	// the wedge comes back into view; a wedge that is not live starts only when in view (-FountainSeen=0: by distance and
	// side only, the old way). The side test (the drum's horizon, WantLive) already leaves out the wedges behind the drum.
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float UnseenPause = 0.25f;

	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0"))
	float ViewMargin = 60.f;

	// The replayed live fall (fount37): the live FLIP fall of one wedge, recorded offline at a finer quality than run
	// time allows (-FountainRecord, from NS_FlipFall_HQ) as a vertex-animation texture, played back in place of the
	// simulation at no simulation cost: ReplayMesh is a static mesh of unconnected triangle slots whose material
	// (an instance of M_FlipWaterVAT holding the texture) puts each corner where the recorded surface had it in the
	// frame shown (custom primitive data 1: the frame's first texture row; 0: the fade, as LiveHide). Each wedge plays
	// the loop from its own point; a second copy half a loop on cross-fades over ReplayBlend seconds where the loop
	// closes, so it has no seam. -FountainReplay=0: the live simulation as before.
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	TObjectPtr<class UStaticMesh> ReplayMesh;

	// the run-in recorded before the loop (-FountainRecordPre frames), faded in over the loop's last as many frames
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "0.05"))
	float ReplayBlend = 0.8f;

	// where in the loop this wedge plays (0..1 of its length)
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live")
	float ReplayPhase = 0.f;

	// the recording's frame rate (-FountainRecordStep x -FountainRecordEvery; -FountainReplayFps overrides)
	UPROPERTY(EditAnywhere, Category = "Colosseum|Live", meta = (ClampMin = "1"))
	float ReplayFps = 30.f;

	// the replay's slot mesh (see ReplayMesh), built from the recorder's note (Saved/fountain_vat.json) by a commandlet
	UFUNCTION(BlueprintCallable, Category = "Colosseum|Live")
	static bool BuildReplayMesh(const FString& Path, class UMaterialInterface* Material, int32 Slots, int32 Width, FVector BoxMin, FVector BoxMax);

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
	double Centre(const class APlayerCameraManager* Camera) const;
	void UpdateSplash();
	void UpdateTurns(float DeltaSeconds);
	void ApplyPause();
	static void PickLive(const class APlayerCameraManager* Camera, UWorld* World);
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

	enum class ELive : uint8 { Off, Filling, On, Leaving, Parked };
	ELive LiveState = ELive::Off;
	float LiveClock = 0.f;
	float Hold = 1.f;
	bool bLog = false;
	bool bLevelShown = true;
	bool bCacheTicking = true;
	bool bFreeze = true;
	bool bSeenGate = true;      // -FountainSeen=0: the live falls run whether or not they are on screen (the old way)
	bool bLivePaused = false;
	bool bUnseenPaused = false; // out of view (UnseenPause)
	bool bTurnPaused = false;   // not this wedge's turn (SimHz)
	bool bPicked = true;        // among the MaxLive nearest the view's middle (PickLive, once a frame for all wedges)
	float PickScore = -2.f;
	float LiveHide = 0.f;
	double LastInView = -1.0e9;

	UPROPERTY(Transient)
	TArray<TObjectPtr<class UNiagaraComponent>> Splashes;

	UPROPERTY(Transient)
	TObjectPtr<class UStaticMeshComponent> Ring;

	// replay: the two copies of the slot mesh (the second drawn only while the first fades over the loop's seam)
	UPROPERTY(Transient)
	TObjectPtr<class UStaticMeshComponent> VatA;
	UPROPERTY(Transient)
	TObjectPtr<class UStaticMeshComponent> VatB;
	bool bReplay = false;
	double ReplayClock = 0.0;
	int32 VatFrames = 0, VatRows = 0, VatPre = 0;
	int32 LastFrameA = -1, LastFrameB = -1;
	float LastWeight = -1.f;
	bool bVatBShown = false;
	bool ReadReplay();
	void UpdateReplay(float DeltaSeconds);
	class UStaticMeshComponent* MakeVat(const TCHAR* Name);
	UNiagaraComponent* MakeLive(const TCHAR* Name, class UNiagaraSystem* System);

	// -FountainRecord=<package of the slot mesh>: record the live fall as ReplayMesh (see above), on the wedge with the
	// HideMesh only, in editor builds
	UPROPERTY(Transient)
	TObjectPtr<class UNiagaraComponent> Recorder;
	FString RecordPath;
	float RecordClock = 0.f;
	void UpdateRecord(float DeltaSeconds);
	bool bSplashOn = false;
	double LastSplashSeen = -1.0e9;
	float FarHz = 0.f;          // -FountainFarHz=<hz>: beyond the live band the cache advances only this often (0: every frame)
	float CacheInterval = 0.f;
	float CacheCheck = 0.f;
};
