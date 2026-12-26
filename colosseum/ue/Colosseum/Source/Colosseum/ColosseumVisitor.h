// The visitor of the walk-through (the shared AMonumentsVisitor): the Colosseum's viewpoints in both states,
// its help text, and the switch between past and present for the tests.

#pragma once

#include "CoreMinimal.h"
#include "MonumentsVisitor.h"
#include "ColosseumVisitor.generated.h"

class AColosseumTime;

UCLASS()
class COLOSSEUM_API AColosseumVisitor : public AMonumentsVisitor
{
	GENERATED_BODY()

public:
	AColosseumVisitor();

	static const FName Past;
	static const FName Ruin;
	static constexpr float HalfHeight = 82.0f;   // cm
	static constexpr float Eye = 66.0f;          // cm above the capsule's centre

	/** The feet and facing of the first viewpoint (the arena), for the game mode's spawn. */
	static FTransform StartTransform();

	virtual void RequestWorldState(FName State) override;
	virtual bool IsWorldReady() const override;
	virtual bool IsViewSettled(FString* Why) const override;

protected:
	virtual FRotator StartRotation() const override;

private:
	AColosseumTime* GetTime() const;
};
