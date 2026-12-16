// A figure in the imperial box: Hadrian and his two guards (ue/scripts/emperor.py places them in the past level, with
// their grooms attached). Each loops its idle; one with a salute plays it once when asked (the film's "raise", the
// H key in the game) and goes back to the idle, blending in and out. In the film the clock is the film's own time
// (AColosseumGameMode::TickFilm), so a part of it renders as in the whole; in the game, the time since the level came in.

#pragma once

#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "GameFramework/Actor.h"
#include "ColosseumFigure.generated.h"

class UAnimSequence;
class USkeletalMeshComponent;

UCLASS()
class COLOSSEUM_API AColosseumFigure : public AActor
{
	GENERATED_BODY()

public:
	AColosseumFigure();

	virtual void Tick(float DeltaSeconds) override;

	static void SetClockAll(const UWorld* World, float Seconds);
	static void SaluteAll(const UWorld* World);

	// the idle's time, the salute's and the salute's weight (0: the idle alone)
	void GetPose(float& IdleTime, float& SaluteTime, float& SaluteWeight) const;

	UPROPERTY(VisibleAnywhere, Category = "Figure")
	TObjectPtr<USkeletalMeshComponent> Body;

	UPROPERTY(EditAnywhere, Category = "Figure")
	TObjectPtr<UAnimSequence> Idle;

	UPROPERTY(EditAnywhere, Category = "Figure")
	TObjectPtr<UAnimSequence> Salute;

	// seconds into the idle at time 0, so that figures side by side do not move together
	UPROPERTY(EditAnywhere, Category = "Figure")
	float IdleOffset = 0.0f;

protected:
	virtual void BeginPlay() override;

private:
	double Clock = 0.0;
	double SaluteStart = -1.0e9;
	bool bFilmClock = false;
};

// Evaluates a figure's idle and salute, blended by its weight; it needs no animation blueprint.
UCLASS(Transient, NotBlueprintable)
class COLOSSEUM_API UColosseumFigureAnim : public UAnimInstance
{
	GENERATED_BODY()

protected:
	virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
	virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;
};
