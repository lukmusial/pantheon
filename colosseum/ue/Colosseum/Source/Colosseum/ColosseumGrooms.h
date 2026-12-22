#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "ColosseumGrooms.generated.h"

class UGroomAsset;

/** The front rows' grooms (a sample, 2026-12-22): the MetaHuman library's beards and brows, re-rooted onto the
 * spectators' own faces in Blender (blender/crowd_grooms.py), need the library grooms' strands out of the editor.
 * AColosseumCrowd shows the results (by default on the Mac; -ColosseumCrowdNoGrooms without). */
UCLASS()
class UColosseumGroomExport : public UBlueprintFunctionLibrary
{
	GENERATED_BODY()

public:
	/** Editor only: a groom's strands as authored (its own frame, cm) to File: "CGS1", the number of groups, then per
	 * group its number of curves and of points, each curve's number of points (int32) and each point's x, y, z and
	 * radius (float). False where there is no groom or no strand data (in a game). */
	UFUNCTION(BlueprintCallable, Category = "Colosseum")
	static bool ExportGroomStrands(UGroomAsset* Groom, const FString& File);
};
