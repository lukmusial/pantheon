// The ghost crowd: every spectator is one instance of a small card; the material does all the movement.
// Seats come from Content/Data/seats.bin (tools/export_seats.py): float32 x, y, z, yaw, tier, random in
// Unreal centimetres and degrees. Nothing ticks, casts shadows, collides or enters Lumen or ray tracing.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumCrowd.generated.h"

class UInstancedStaticMeshComponent;

UCLASS()
class COLOSSEUM_API AColosseumCrowd : public AActor
{
	GENERATED_BODY()

public:
	AColosseumCrowd();

	void SetShown(bool bShown);
	int32 NumSeats() const { return Seats; }

protected:
	virtual void BeginPlay() override;

private:
	UPROPERTY()
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> Groups;

	int32 Seats = 0;
};
