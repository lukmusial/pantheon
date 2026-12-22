// The browser version's architecture collision, cooked at load from compact mesh data (web maps only).
//
// The web maps' architecture copies (ue/scripts/web_arch.py) cook no collision triangles of their own: their exact
// collision triangles ship in Content/WebData/coll.bin (staged only for the web, WasmGame.ini) as positions on a
// fine lattice (delta-coded per axis) and delta-coded indices, which the pak compresses to a fraction of a cooked Chaos
// trimesh. At load this actor decodes each mesh once, cooks its trimesh on the task threads
// (UBodySetup::CreatePhysicsMeshesAsync) and makes it the mesh's own body setup, so every component that draws the mesh
// (an instanced one per instance) collides with it like the Mac's mesh.
// AColosseumTime counts the level as ready only once this is done. Without coll.bin (the Mac app) it does nothing.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Interfaces/Interface_CollisionDataProvider.h"
#include "ColosseumWebCollision.generated.h"

class UBodySetup;
class ULevel;
class ULevelStreaming;
class UStaticMeshComponent;

// One mesh's collision triangles, decoded from coll.bin; the body setup every component of the mesh shares
UCLASS()
class UColosseumWebCollisionMesh : public UObject, public IInterface_CollisionDataProvider
{
	GENERATED_BODY()
public:
	UPROPERTY()
	TObjectPtr<UBodySetup> BodySetup;
	TArray<FVector3f> Vertices;
	TArray<FTriIndices> Indices;
	FBox3f Box = FBox3f(ForceInit);
	bool bCooked = false;

	virtual bool GetPhysicsTriMeshData(FTriMeshCollisionData* CollisionData, bool InUseAllTriData) override;
	virtual bool ContainsPhysicsTriMeshData(bool InUseAllTriData) const override { return Indices.Num() > 0; }
	virtual bool WantsNegXTriMesh() override { return false; }
};

UCLASS()
class COLOSSEUM_API AColosseumWebCollision : public AActor
{
	GENERATED_BODY()
public:
	AColosseumWebCollision();
	// Spawns the builder for these (web) levels, when coll.bin exists (the builder; null without a world). A level loaded
	// later (the web's other state, AColosseumTime) gets a builder of its own
	static AColosseumWebCollision* Start(UWorld* World, const TArray<ULevelStreaming*>& InLevels);
	// True when no builder runs in World or it has finished
	static bool IsDone(const UWorld* World);
	// This builder has finished (or had no coll.bin)
	bool IsFinished() const { return bDone; }

	virtual void Tick(float DeltaSeconds) override;

private:
	bool Load();
	UColosseumWebCollisionMesh* MeshFor(const FString& Path, const UStaticMeshComponent* From);
	void Finish();

	TArray<TWeakObjectPtr<ULevelStreaming>> Levels;
	TSet<TWeakObjectPtr<ULevel>> Handled;
	TArray<uint8> Data;
	TMap<FString, int32> Offsets;   // mesh path -> its record in Data
	UPROPERTY()
	TMap<FString, TObjectPtr<UColosseumWebCollisionMesh>> Meshes;
	TArray<TPair<TWeakObjectPtr<UStaticMeshComponent>, TWeakObjectPtr<UColosseumWebCollisionMesh>>> Waiting;
	float Grid = 1.0f;   // cm per position step
	bool bParallelogram = false;   // CWC2: a new vertex is stored as its change from the parallelogram prediction
	int32 Pending = 0;
	int64 Triangles = 0;
	double StartTime = 0.0, DecodeSeconds = 0.0;
	bool bDone = false;
};
