// The visitor of a monument walk-through (from the Pantheon's APantheonVisitor): walks with collision, climbs
// steps, flies (F), zooms the lens, jumps between viewpoints (Tab), shows a help overlay (H). Input is built in
// code (Enhanced Input objects made at start), so the project needs no input assets.
//
// A game subclasses it (or sets it up from its game mode) and hands in what is its own: the viewpoints, the help
// lines, the exposure rule, the quality levels, and, for worlds with more than one state (the Colosseum's past and
// ruin), how to change state. Viewpoints carry the state they belong to; Tab goes through those of the current state.
//
// Test modes, all on the command line with the game's prefix (CommandPrefix, "Monuments" unless the game sets it):
//   -<P>Tour                    every viewpoint (of every state in TourStates): walk forwards two seconds, measure
//                               the frame rate, screenshot to Saved/Tour, quit
//   -<P>Shots=<file>            screenshots from listed camera places (see LoadShots), then quit
//   -<P>InvaderTour=<folder>    every hidden mosaic: stand where it is to be found, look at it, check that it counts
//                               as found, screenshot; then check none shows from the first viewpoint; report; quit
//                               (with -MonumentsFastWaits each wait ends once the visitor is at rest and the find
//                               has counted, the fixed times staying the upper limits; without it they are fixed)
//   -<P>ViewTour                the viewpoints as a player sees them with Tab (and the state switch): in each state
//                               of TourStates the place it starts at, then Tab through that state's viewpoints (the
//                               whole set: one Tab more before the switch, as the Colosseum's 'views' fixture); at each
//                               it waits until the view is ready (UpdateViewReady: at rest, nothing left to stream, the
//                               exposure settled, the game's own IsViewSettled), then logs `HARNESS SHOT v_<s><k>` for
//                               the web harness's page shot, holds the view a moment and goes on; the old fixed time stays
//                               the upper limit. A line a view to Saved/ViewTour/report.txt and the log; then
//                               `HARNESS EXIT 0` and quit. -<P>ViewTourCount=<n> views a state (default all),
//                               -<P>ViewTourMin=<s> (1), -<P>ViewTourMax=<s> (7), -<P>ViewTourHold=<s> (0.5), -<P>ViewTourFrames=<n> (100:
//                               the temporal history's settle; the Pantheon's web stills match the old 7-10 s ones in
//                               sharpness from about 96 frames, 2 s at 54 fps, not at 44);
//                               ViewTourMin = ViewTourMax gives the old fixed wait, for a before and after. The eye
//                               adapts at once in these modes (-<P>ViewTourExposureSpeed=<EV/s>, 100; 0: the level's).
//   -<P>ShotsReady              with -<P>Shots: each shot is taken once the view is ready (as above), its listed wait
//                               staying the upper limit
//   -<P>Quality=1|2|3           start at that quality (if the game offers quality levels)

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Character.h"
#include "InputActionValue.h"
#include "Monuments.h"
#include "MonumentsFloor.h"
#include "MonumentsVisitor.generated.h"

class AMonumentsInvaders;
class UCameraComponent;
class UPointLightComponent;
class UInputAction;
class UInputMappingContext;

/** A place to jump to with Tab: eye position and look-at point in Blender metres, the state it belongs to (none:
 * all), and whether it is seen flying. */
struct FMonumentsViewpoint
{
	FString Name;
	FVector Position;
	FVector LookAt;
	FName State;
	bool bFly = false;
};

/** A camera place for -<P>Shots: eye and look-at (Blender metres), field of view, wait, world state. */
struct FMonumentsShot
{
	FString Name;
	FVector Position;
	FVector LookAt;
	float Fov = 90.0f;
	float Wait = -1.0f;   // seconds before the screenshot; below 0: -<P>ShotWait
	FName State;
};

UCLASS()
class MONUMENTS_API AMonumentsVisitor : public ACharacter
{
	GENERATED_BODY()

public:
	AMonumentsVisitor();

	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void PawnClientRestart() override;

	// ---- the game's data (set in the subclass's constructor)
	TArray<FMonumentsViewpoint> Viewpoints;
	TArray<FString> HelpLines;
	FString CommandPrefix = TEXT("Monuments");
	float HelpSeconds = 25.0f;          // the help hides itself after this long, unless toggled by hand
	bool bQualityKeys = true;           // 1 2 3 set the quality (ApplyQuality)
	/** A faint light the visitor carries (candela, no shadows, LanternRadius cm): in passages no daylight reaches,
	 *  where the eye would adapt, it shows the walls; in daylight it is lost. 0: none. -<Prefix>Lantern=<cd> sets it. */
	float LanternCandela = 0.0f;
	float LanternRadius = 900.0f;
	bool bManualExposure = false;       // the camera's exposure is manual, TargetExposure() EV; otherwise the level's
	float EyeAboveCapsuleCentre = 64.0f;   // cm; capsule half height 88, so the eye is at 1.52 m
	float FallLimit = -5000.0f;         // cm: below this the visitor is taken back to the first viewpoint
	TArray<FName> TourStates;           // the states the tour goes through (empty: the current one only)

	// ---- world state (game-defined, e.g. past / ruin)
	/** The game tells the visitor the state changed (Tab then offers that state's viewpoints). */
	void SetWorldState(FName State);
	/** Tests ask the game for a state, at once; the game calls SetWorldState back. */
	virtual void RequestWorldState(FName State) {}
	/** False while the game is loading or switching (tests wait). */
	virtual bool IsWorldReady() const { return true; }

	/** After the world changed under the visitor: if it is in a wall or above a void, onto the nearest free floor
	 * below or beside it, otherwise flying. */
	Monuments::EStand StandOnFreeFloor();
	Monuments::FCapsuleProbe MakeProbe() const;

	/** Puts the visitor's eye at Eye (cm) looking at LookAt, walking (falling onto the floor) or flying. */
	void PlaceEye(const FVector& Eye, const FVector& LookAt, bool bFly);
	void GoTo(int32 Index);
	/** The viewpoint of that name in the current state (or of any state), or -1. */
	int32 FindViewpoint(const FString& Name) const;

	// ---- read by the HUD
	bool IsFlying() const;
	float GetZoom() const { return 90.0f / CurrentFov; }
	float GetExposure() const { return CurrentExposure; }
	float GetExposureOffset() const { return ExposureOffset; }
	const FString& GetViewpointName() const { return ViewpointName; }
	int32 GetQualityLevel() const { return QualityLevel; }
	/** A test mode runs (or, in a game that records films from the visitor, a film): no help, no status, no Tab. */
	virtual bool IsTesting() const { return bTour || Shots.Num() > 0 || bInvaderTour || bViewTour; }
	/** -<P>ViewTour: the views are shot as a player sees them, so the HUD's status line stays. */
	bool IsViewTouring() const { return bViewTour; }
	/** Test modes: whether what the game itself adds to the view has settled (figures faded in, LODs changed); the
	 * view tour and -<P>ShotsReady wait for it. Why: what is still pending, for the report. */
	virtual bool IsViewSettled(FString* Why) const { return true; }
	AMonumentsInvaders* GetInvaders() const;
	bool bShowHelp = true;

protected:
	virtual void BeginPlay() override;

	/** Exposure compensation (EV) for where the visitor is; bManualExposure uses it as the camera's exposure, otherwise
	 * it biases the level's auto exposure. Default: the offset set with [ and ]. */
	virtual float TargetExposure() const { return ExposureOffset; }
	/** 1 smooth, 2 balanced, 3 detailed. Default: scalability high, high, epic at 50, 67, 67 % resolution. */
	virtual void ApplyQuality(int32 Level);
	/** A key the game handles itself (bound to the player controller's input by the game) needs nothing here. */

	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(VisibleAnywhere, Category = "Visitor")
	TObjectPtr<UPointLightComponent> Lantern;

	float TargetFov = 90.0f;
	float CurrentFov = 90.0f;
	float CurrentExposure = 0.0f;
	float ExposureOffset = 0.0f;
	int32 QualityLevel = 1;
	FName WorldState;

private:
	UPROPERTY()
	TObjectPtr<UInputMappingContext> Mapping;
	UPROPERTY()
	TObjectPtr<UInputAction> MoveAction;
	UPROPERTY()
	TObjectPtr<UInputAction> LookAction;
	UPROPERTY()
	TObjectPtr<UInputAction> UpDownAction;
	UPROPERTY()
	TObjectPtr<UInputAction> JumpAction;
	UPROPERTY()
	TObjectPtr<UInputAction> SprintAction;
	UPROPERTY()
	TObjectPtr<UInputAction> FlyAction;
	UPROPERTY()
	TObjectPtr<UInputAction> ZoomAction;
	UPROPERTY()
	TObjectPtr<UInputAction> ZoomHoldAction;
	UPROPERTY()
	TObjectPtr<UInputAction> ResetAction;
	UPROPERTY()
	TObjectPtr<UInputAction> ExposureAction;
	UPROPERTY()
	TObjectPtr<UInputAction> ViewpointAction;
	UPROPERTY()
	TObjectPtr<UInputAction> HelpAction;
	UPROPERTY()
	TObjectPtr<UInputAction> QualityAction;
	UPROPERTY()
	TObjectPtr<UInputAction> QuitAction;

	void BuildInput();
	void Move(const FInputActionValue& Value);
	void Look(const FInputActionValue& Value);
	void UpDown(const FInputActionValue& Value);
	void SprintOn(const FInputActionValue& Value);
	void SprintOff(const FInputActionValue& Value);
	void ToggleFly(const FInputActionValue& Value);
	void Zoom(const FInputActionValue& Value);
	void ZoomHoldOn(const FInputActionValue& Value);
	void ZoomHoldOff(const FInputActionValue& Value);
	void ResetView(const FInputActionValue& Value);
	void NudgeExposure(const FInputActionValue& Value);
	void NextViewpoint(const FInputActionValue& Value);
	void ToggleHelp(const FInputActionValue& Value);
	void SetQuality(const FInputActionValue& Value);
	void Quit(const FInputActionValue& Value);
	void ApplySpeeds();
	void QuitGame();

protected:
	/** The view held through the first moments: the first viewpoint's, unless the game starts the visitor elsewhere. */
	virtual FRotator StartRotation() const;

private:

	int32 ViewpointIndex = 0;
	FString ViewpointName;
	bool bStartViewSet = false;
	static constexpr float LookSettleSeconds = 1.0f;
	bool bHelpTimedOut = false;
	bool bSprint = false;
	bool bZoomHold = false;

	// -<P>Tour
	void TickTour(float DeltaSeconds);
	bool bTour = false;
	TArray<TPair<FName, int32>> TourSteps;
	int32 TourStep = -1;
	float TourTime = 0.0f;
	bool bTourShot = false;
	int32 TourFrames = 0;
	float TourFrameTime = 0.0f;

	// -<P>Shots
	void LoadShots(const FString& File);
	void TickShots(float DeltaSeconds);
	TArray<FMonumentsShot> Shots;
	int32 ShotIndex = -1;
	float ShotTime = 0.0f;
	float ShotWait = 4.0f;
	float ShotStart = 0.0f;
	float ShotNext = 0.0f;
	bool bShotTaken = false;
	bool bShotPlaced = false;

	// -<P>InvaderTour
	void TickInvaderTour(float DeltaSeconds);
	bool bInvaderTour = false;
	FString InvaderTourDir;
	TArray<int32> InvaderOrder;
	int32 InvaderStep = -1;
	float InvaderTime = 0.0f;
	float InvaderFoundAt = -1.0f;
	bool bInvaderShot = false;
	bool bInvaderEarlyShot = false;     // the shot came before the fixed 3 s: the check follows six frames after it
	bool bInvaderSettled = false;
	int32 InvaderShotFrames = 0;
	Monuments::FRestCheck InvaderRest;
	int32 InvaderPassed = 0;

	// -<P>ViewTour, and the readiness test it shares with -<P>ShotsReady
	void TickViewTour(float DeltaSeconds);
	void ResetViewReady();
	bool UpdateViewReady(float DeltaSeconds, FString& Why);
	bool bViewTour = false;
	bool bShotsReady = false;
	int32 ViewTourStep = -1;            // the state's index in TourStates x the view's in that state
	int32 ViewTourState = 0;
	int32 ViewTourCount = 0;
	float ViewTourTime = -1.0f;         // below 0: to be placed (once the world is ready)
	float ViewTourMin = 1.0f;
	float ViewTourMax = 7.0f;
	float ViewTourHold = 0.5f;
	int32 ViewTourFrames = 100;
	float ViewTourShotAt = -1.0f;
	float ViewTourRun = 0.0f;
	FString ViewTourShot;
	TArray<FString> ViewTourReport;
	Monuments::FRestCheck ViewRest;
	int32 ViewFrames = 0;
	int32 StreamQuietFrames = 0;
	TArray<TPair<float, float>> ExposureSeen;   // (seconds since placed, log2 of the engine's eye adaptation exposure)
	float ViewElapsed = 0.0f;
	TSharedPtr<class FMonumentsExposureWatch, ESPMode::ThreadSafe> ExposureWatch;
	bool bInstantExposure = false;     // the test modes made the eye adapt at once (BeginPlay)
};
