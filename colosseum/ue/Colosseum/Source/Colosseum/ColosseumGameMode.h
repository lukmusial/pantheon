// Spawns the time switch. Keys: T past / ruin, G ghosts, 1 2 3 crowd of 50, 75 or 100 %.
// The walk-through: the visitor (AColosseumVisitor, walking and flying), the help overlay and the hidden tile
// mosaics (the shared Monuments plugin). Film and bench keep the plain flying camera (ADefaultPawn).
// -ColosseumWalkTest=<folder>: collision and switch tests in both states (AColosseumWalkTests).
// -ColosseumBench=<folder>: measures fixed viewpoints with and without ghosts, films two switches, quits.
// -ColosseumFilm=<file>: flies a scripted camera path, saves every frame and a cue sheet for the sound, quits
// (see LoadFilm).
// Look samples (Development builds only): -ColosseumGlass=<opacity face>,<sheen face> draws the browser fountain's
// glass falls (MI_WebFallsLiquid) with those two parameters through one dynamic instance; -ColosseumFilmRealTime flies
// the film on the game's own clock and saves no frames (the browser page is recorded as video instead).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "ColosseumGameMode.generated.h"

class AColosseumSound;
class AColosseumTime;
class AMonumentsInvaders;

UCLASS()
class COLOSSEUM_API AColosseumGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AColosseumGameMode();

	virtual void Tick(float DeltaSeconds) override;
	virtual void RestartPlayer(AController* NewPlayer) override;
	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;

protected:
	virtual void BeginPlay() override;

private:
	struct FStep
	{
		FString Name;
		FVector Eye;      // Blender metres
		FVector LookAt;
		bool bPast = true;
		bool bGhosts = false;
		bool bSwitch = false;
		float Fov = 90.0f;
		int32 Quality = 3;
		float Roll = 0.0f;  // degrees, the film's banking into turns
		FString Exec;       // a console command run as the view is taken up (bench view files: "exec <command>" lines)
	};

	void Place(const FStep& Step) const;
	void SetQuality(int32 Quality) const;
	void QualityLow() { SetQuality(1); }
	void QualityMid() { SetQuality(2); }
	void QualityHigh() { SetQuality(3); }
	void Shoot(const FString& Name) const;
	void TickBench(float DeltaSeconds);

	/** A camera key of the film: when, where (Blender metres), what it looks at, field of view. */
	struct FFilmKey
	{
		float Time = 0.0f;
		FVector Eye;
		FVector LookAt;
		float Fov = 70.0f;
		float Roll = 0.0f;  // degrees, optional ninth column
	};
	bool LoadFilm(const FString& File);
	void TickFilm(float DeltaSeconds);
	void FilmEvent(const FString& What);
	TArray<FFilmKey> Film;
	TArray<TPair<float, FString>> FilmEvents;   // sorted by time
	/** follow <from> <to> look|both <x y>: between those times the look-at (and the eye) move with the fight,
	 * by how far it is from x y (Blender metres, where the keys were written for it). */
	struct FFilmFollow
	{
		float T0 = 0.0f;
		float T1 = 0.0f;
		bool bEye = false;
		FVector From = FVector::ZeroVector;
		int32 Bout = 0;
	};
	TArray<FFilmFollow> FilmFollows;
	int32 NextEvent = 0;
	FString FilmDir;
	int32 FilmTick = -1;
	int32 FilmWarmFrames = 0;
	int32 FilmStep = 1;
	float FilmFps = 30.0f;
	float FilmStart = 0.0f;   // seconds of the film to begin at (a test of a later part)
	float FilmEnd = -1.0f;
	bool bFilmRealTime = false;   // -ColosseumFilmRealTime (not in Shipping): the film's clock is the game's
	float FilmClock = -1.0f;      // seconds since the levels were ready, with bFilmRealTime (-1: not yet)
	/** -ColosseumGlass (not in Shipping): the one dynamic instance the web fountain's falls draw with. */
	UPROPERTY()
	TObjectPtr<class UMaterialInstanceDynamic> GlassSample;
	FVector2f GlassFace = FVector2f(-1.0f);
	float GlassCheck = 0.0f;
	void TickGlassSample(float DeltaSeconds);
	FString Cues;

	UPROPERTY()
	TObjectPtr<AColosseumTime> Time;
	UPROPERTY()
	TObjectPtr<AColosseumSound> Sound;
	UPROPERTY()
	TObjectPtr<AMonumentsInvaders> Invaders;
	bool bFilmRecording = false;
	/** Neither film nor bench: the walk-through with the visitor. */
	bool bWalk = true;
	void StartWalk();
	/** -ColosseumTrace: once a second a "UE_RUN VISITOR" line with the visitor's place and movement (the web tests). */
	bool bTrace = false;
	float TraceTime = 0.0f;
	void TickTrace(float DeltaSeconds);

	FString BenchDir;
	TArray<FStep> Steps;
	int32 StepIndex = -1;
	float StepTime = 0.0f;
	int32 Frames = 0;
	double FrameSum = 0.0;
	double GpuSum = 0.0;
	double GameSum = 0.0;     // the game thread's and the render thread's busy time (ms, GGameThreadTime, GRenderThreadTime)
	double RenderSum = 0.0;
	bool bShot = false;
	bool bProfile = false;     // -ColosseumBenchProfile: a ProfileGPU table per view in the log
	bool bProfiled = false;
	float EarlyShot = 0.f;      // -ColosseumBenchEarly=<s>: a shot <s> s into each view as well
	bool bEarlyShot = false;
	int32 SwitchShot = 0;
	bool bSaveSwitch = false;   // saving every frame slows the switch, so timing runs leave it off
	FString Report;
};
