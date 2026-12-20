// The help overlay (H), a one-line status, and the brief "Invader found" line.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "MonumentsHUD.generated.h"

UCLASS()
class MONUMENTS_API AMonumentsHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

	/** Extra words for the status line (the game's state, e.g. "130 AD" or "today"). */
	TFunction<FString()> StatusExtra;
	/** The whole status line instead of the default one (a game's own words). */
	TFunction<FString()> StatusLine;
	float FoundSeconds = 4.0f;   // how long the "found" line stays
};
