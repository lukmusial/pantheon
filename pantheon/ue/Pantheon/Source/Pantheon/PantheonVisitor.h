// The visitor of the walk-through (follow-up F2), on the shared AMonumentsVisitor (shared/ue/Plugins/Monuments):
// walking with collision, flying, zoom, viewpoints, help, quality and the test modes come from there. Here are
// the Pantheon's own: its viewpoints and help text, the film exposure by place, its quality settings (volumetric
// fog, Lumen, the fires' shadows), the ghosts (G), the leak test's seeds, and the films recorded from the game.
//
//   -PantheonTour, -PantheonShots=<file>, -PantheonInvaderTour=<folder>, -PantheonQuality=1|2|3   (the plugin's)
//   -PantheonLeakTest=<file>   look for holes in the walls with the visitor's capsule, write them out, quit
//   -PantheonGhosts            start with the ghosts on
//   -PantheonFilm=<file>       fly a scripted camera path and save every frame (see LoadFilm)

#pragma once

#include "CoreMinimal.h"
#include "MonumentsVisitor.h"
#include "PantheonVisitor.generated.h"

class UInputAction;
class UInputMappingContext;

/** A camera key for -PantheonFilm: when, where, what it looks at, field of view and exposure (EV). */
struct FPantheonFilmKey
{
	float Time = 0.0f;
	FVector Position;   // Unreal cm
	FVector LookAt;
	float Fov = 75.0f;
	float EV = 5.0f;
};

UCLASS()
class PANTHEON_API APantheonVisitor : public AMonumentsVisitor
{
	GENERATED_BODY()

public:
	APantheonVisitor();

	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;
	virtual void PawnClientRestart() override;

	/** Blender metres (Z up, +Y towards the entrance) to Unreal centimetres (Y flipped). */
	static FVector ToUnreal(const FVector& BlenderMetres) { return FVector(BlenderMetres.X, -BlenderMetres.Y, BlenderMetres.Z) * 100.0; }
	static FVector ToBlender(const FVector& UnrealCm) { return FVector(UnrealCm.X, -UnrealCm.Y, UnrealCm.Z) / 100.0; }

	/** Spawn transform for the first viewpoint (the forecourt, facing the portico). */
	static FTransform StartTransform();

	bool IsFilming() const { return Film.Num() > 0; }
	/** Nothing over the picture while a film is recorded either. */
	virtual bool IsTesting() const override { return Super::IsTesting() || IsFilming(); }

protected:
	virtual void BeginPlay() override;
	virtual float TargetExposure() const override;
	virtual void ApplyQuality(int32 Level) override;

private:
	// G: the ghosts, on a mapping context of its own beside the plugin's
	UPROPERTY()
	TObjectPtr<UInputMappingContext> PantheonMapping;
	UPROPERTY()
	TObjectPtr<UInputAction> GhostAction;
	void BuildPantheonInput();
	void ToggleGhosts(const FInputActionValue& Value);

	void SetGhosts(bool bOn, float PrerollSeconds = 0.0f, float PriestPrerollSeconds = 0.0f);
	TWeakObjectPtr<AActor> Ghosts;   // the F3 ghost driver while ghosts are on

	// -PantheonFilm=<file>: fly a scripted camera path and save every frame (see LoadFilm)
	void LoadFilm(const FString& File);
	void TickFilm();
	TArray<FPantheonFilmKey> Film;
	/** "follow" in a film: from T0 to T1 the camera stands behind a ghost, on the line from what the
	 * camera looks at through the ghost (so the ghost is in the foreground of its goal), Back metres
	 * behind it, Side to the right, Height above the floor; Ease seconds to get there and away. */
	struct FFilmFollow
	{
		float T0 = 0.0f, T1 = 0.0f;
		int32 Ghost = 0;
		float Back = 2.0f, Side = 0.6f, Height = 1.8f, Ease = 3.0f;
	};
	TArray<FFilmFollow> FilmFollows;
	float FilmPreroll = 0.0f;
	float FilmPriestPreroll = 0.0f;
	FVector FilmFollowEye = FVector::ZeroVector;
	bool bFilmFollowing = false;
	FString FilmOut;
	float FilmFps = 30.0f;
	float FilmSpeed = 1.0f;   // film seconds (the keys' and the ghosts' time) per second of the recording
	int32 FilmStep = 1;
	int32 FilmWarmFrames = 0;
	int32 FilmTick = -1;
};
