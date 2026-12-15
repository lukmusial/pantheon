// Parts that stand many times (columns, benches, masts): one instanced mesh component each, filled by
// ue/scripts/build_scene.py and saved with the level.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumParts.generated.h"

class UStaticMesh;

UCLASS()
class COLOSSEUM_API AColosseumParts : public AActor
{
	GENERATED_BODY()

public:
	AColosseumParts();

	UFUNCTION(BlueprintCallable, Category = "Colosseum")
	void AddPart(UStaticMesh* Mesh, const TArray<FTransform>& Where, bool bCollide);

	/** Import settings the Python API cannot reach in a commandlet: no Nanite, more Lumen captures for concave pieces. */
	UFUNCTION(BlueprintCallable, Category = "Colosseum")
	static void PrepareMesh(UStaticMesh* Mesh, int32 LumenCards);

	/** Levels of detail made by Unreal's mesh reduction: X = share of the triangles, Y = screen size from which the level is used. */
	UFUNCTION(BlueprintCallable, Category = "Colosseum")
	static void SetDetailLevels(UStaticMesh* Mesh, const TArray<FVector2D>& Levels);
};
