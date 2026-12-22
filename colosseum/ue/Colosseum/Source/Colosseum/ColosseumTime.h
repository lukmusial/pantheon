// Switching between the past and the ruin. Both levels stay loaded, one is visible and collides.
// On Switch(): the finished picture of one frame is copied; a post-process material shows that copy over
// the new picture; behind it the levels swap and Lumen settles; then the copy dissolves outwards from the
// visitor, by the distance of what stands behind it in the new picture.
// The browser version loads the state not shown at the start (the ruin, today) only after the page's ready, so the
// visitor walks sooner: a switch asked for before it is there waits for it (IsSwitchWaiting, shown on the status line).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumTime.generated.h"

class AColosseumArena;
class AColosseumCrowd;
class ULevelStreamingDynamic;
class UMaterialInstanceDynamic;
class UPostProcessComponent;
class UTextureRenderTarget2D;

UCLASS()
class COLOSSEUM_API AColosseumTime : public AActor
{
	GENERATED_BODY()

public:
	AColosseumTime();

	virtual void Tick(float DeltaSeconds) override;

	/** Start a switch; ignored while one is running. While the other state is still loading (web), the switch waits
	 * for it; a second press calls it off. */
	void Switch();
	/** At once, without the dissolve (start-up, tests). */
	void SetPast(bool bInPast);
	void SetGhosts(bool bOn);
	void ToggleGhosts() { SetGhosts(!bGhosts); }
	AColosseumCrowd* GetCrowd() const { return Crowd; }
	AColosseumArena* GetArena() const { return Arena; }

	bool IsPast() const { return bPast; }
	bool HasGhosts() const { return bGhosts; }
	bool IsSwitching() const { return Stage != EStage::Idle; }
	/** Both states loaded, the shown one visible and colliding, the other hidden. */
	bool IsReady() const;
	/** The shown state is loaded, visible and collides (the other may still be loading: web). */
	bool IsShownReady() const;
	/** A switch was asked for and waits for the other state to load (web). */
	bool IsSwitchWaiting() const { return bSwitchWaiting; }

	/** The state changed (SetPast, or a switch's swap). */
	DECLARE_MULTICAST_DELEGATE_OneParam(FOnState, bool /*bPast*/);
	FOnState OnStateChanged;
	/** During a switch, right after the swap: the new state is visible and collides, the old picture still covers it
	 * (the walk-through moves the visitor onto free floor here). */
	FSimpleMulticastDelegate OnSwapped;

	/** Frames Lumen gets behind the frozen picture, and how long the wave takes. */
	int32 SettleFrames = 14;
	float WaveSeconds = 1.1f;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	enum class EStage : uint8 { Idle, Copy, Swap, Settle, Wave };

	void ApplyVisibility();
	ULevelStreamingDynamic* LoadState(bool bPastState);
#if !UE_BUILD_SHIPPING
	void ApplyLookSamples();
#endif
	void SetInputLocked(bool bLocked) const;

	UPROPERTY()
	TObjectPtr<ULevelStreamingDynamic> PastLevel;
	UPROPERTY()
	TObjectPtr<ULevelStreamingDynamic> RuinLevel;
	TWeakObjectPtr<class AColosseumWebCollision> PastCollision;
	TWeakObjectPtr<class AColosseumWebCollision> RuinCollision;
	UPROPERTY()
	TObjectPtr<AColosseumCrowd> Crowd;
	UPROPERTY()
	TObjectPtr<AColosseumArena> Arena;
	UPROPERTY()
	TObjectPtr<UPostProcessComponent> Post;
	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> Dissolve;
	UPROPERTY()
	TObjectPtr<UTextureRenderTarget2D> OldPicture;

	TSharedPtr<class FFrameCopy, ESPMode::ThreadSafe> Copier;
	EStage Stage = EStage::Idle;
	int32 StageFrames = 0;
	int32 PrewarmFrames = 60;
	float WaveTime = 0.0f;
	double SwitchStart = 0.0;
	float LongestFrame = 0.0f;
	bool bPast = false;
	bool bGhosts = false;
	bool bWebMaps = false;
	bool bRuinLater = false;       // web: the ruin's level is loaded after the page's ready (or once it is shown)
	bool bSwitchWaiting = false;
};
