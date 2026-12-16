// The ghost crowd: every spectator is one instance of a small card; the material does all the movement.
// Seats come from Content/Data/seats.bin (tools/export_seats.py): float32 x, y, z, yaw, tier, random in
// Unreal centimetres and degrees. No card ticks, casts shadows, collides or enters Lumen or ray tracing.
//
// Each seat gets its dress here, once, by its tier (the seating law: togas at the front, plainer dress
// higher up, the women in the wooden gallery, the poorest standing on the roof). The cards are grouped
// by wedge, tier and share: share 0 is half the crowd, 1 and 2 a quarter each, so quality 1, 2 and 3
// show 50, 75 and 100 % of it by hiding whole groups. One material instance serves every group: the
// arena sets the excitement and the wave on it.
//
// Near the visitor a card looks flat, so the nearest seats, up to MaxNear of them within 7.5 m, get the
// same figure as a mesh instead, cross-faded with their cards up to the farthest seat given a mesh
// (/Game/Runtime/Ghost<kind>, blender/crowd_meshes.py): see-through, glowing at its edges. Whether
// such a spectator sits or cheers follows the cards' rule, worked out here for those few.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumCrowd.generated.h"

class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;

UCLASS()
class COLOSSEUM_API AColosseumCrowd : public AActor
{
	GENERATED_BODY()

public:
	AColosseumCrowd();

	void SetShown(bool bShown);
	/** 1, 2 or 3: half, three quarters or all of the crowd. */
	void SetQuality(int32 InQuality);
	int32 GetQuality() const { return Quality; }
	/** How much the whole crowd cheers (0-1), and a wave of cheering at an azimuth round the arena
	 * (radians, Unreal's atan2(y, x)) with its strength (0-1). */
	void SetMood(float Excitement, float WaveAngle, float WaveStrength);
	int32 NumSeats() const { return Seats; }
	int32 NumShown() const;

	/** The seated kind of figure (crowd_figures.py) for a seat's random value and tier. */
	static int32 KindFor(float Random, int32 Tier);

protected:
	virtual void BeginPlay() override;

public:
	virtual void Tick(float DeltaSeconds) override;

private:
	void ApplyVisibility();
	void UpdateNear();

	struct FNearSeat
	{
		FVector Pos;
		float Yaw, Random, Azimuth, Size;
		int32 Kind, Share;
	};
	TArray<FNearSeat> AllSeats;
	TMap<FIntPoint, TArray<int32>> SeatCells;    // seats by 3 m square, for the near ghosts
	UPROPERTY()
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> NearKinds;   // one per kind of figure
	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> NearMaterial;
	TArray<TPair<int32, float>> NearShown;       // seat * 8 + kind of each near ghost and its weight, as last placed
	float MoodExcitement = 0.1f, MoodWaveAngle = 0.0f, MoodWaveStrength = 0.0f;
	static constexpr int32 MaxNear = 160;

	UPROPERTY()
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> Groups;
	TArray<int32> GroupShare;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> Material;

	int32 Seats = 0;
	int32 Quality = 3;
	bool bShown = false;
};
