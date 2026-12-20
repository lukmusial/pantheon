// Small tile mosaics of pixel creatures hidden about a monument, to be found on foot.
//
// The list comes from a JSON file the game ships (Content/Data/invaders.json), one entry a mosaic:
//     {"slot": "<save slot>", "mesh_path": "/Game/Invaders/", "radius": 5.0,
//      "invaders": [{"name": "...", "design": "...", "state": "past", "position": [x, y, z], "normal": [x, y, z],
//                    "up": [x, y, z], "from": [x, y, z], "hint": "..."}, ...]}
// or, from code, Place(list). An entry may give its own "radius" (metres), and a "level_mesh" (an asset path):
// then the mosaic is already in the level, as a static mesh of that name, and is only counted, not placed.
// Places in the file are in Blender metres. position is the middle of the mosaic on the surface, normal points out of it, up is the
// mosaic's up (default: world up, or towards +X on a floor or ceiling), from is a floor point where a visitor can
// stand to find it (the tests go there); "fly": true marks one that is found flying (From is then where the capsule
// hovers). The mesh is <mesh_path>SM_Invader_<design>, built lying in the Y-Z
// plane and facing +X (shared/blender/invaders.py). state: the world state the mosaic exists in (empty: all).
//
// A mosaic counts as found when the camera is within radius metres, it is on screen, its face is turned to the
// camera and nothing stands between. Then a short chime, a line on the HUD, and the find is saved (SaveGame slot).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "GameFramework/SaveGame.h"
#include "MonumentsInvaders.generated.h"

class UStaticMeshComponent;

UCLASS()
class MONUMENTS_API UMonumentsSaveGame : public USaveGame
{
	GENERATED_BODY()

public:
	UPROPERTY()
	TArray<FString> Found;
};

struct FMonumentsInvader
{
	FString Name;
	FString Design;
	FString Hint;
	FName State;
	FVector Position = FVector::ZeroVector;   // cm
	FVector Normal = FVector::XAxisVector;
	FVector Up = FVector::ZAxisVector;
	FVector From = FVector::ZeroVector;       // cm, feet
	bool bFly = false;                        // to be found flying (no floor at From)
	float Radius = 0.0f;                      // cm within which it counts as found; 0: AMonumentsInvaders::FindRadius
	FString LevelMesh;                        // already in the level as this static mesh (not placed); empty: placed
	bool bFound = false;
	UStaticMeshComponent* Mesh = nullptr;   // held by AMonumentsInvaders::Meshes
};

UCLASS()
class MONUMENTS_API AMonumentsInvaders : public AActor
{
	GENERATED_BODY()

public:
	AMonumentsInvaders();

	virtual void Tick(float DeltaSeconds) override;

	/** Reads the list and places the mosaics. False if the file cannot be read. */
	bool Load(const FString& JsonFile);
	/** Places the mosaics of a list made in code (positions in cm, as FMonumentsInvader), and reads the saved finds.
	 * Mosaics with a LevelMesh are looked for in the level; those not found there are left out. */
	void Place(const TArray<FMonumentsInvader>& List);
	/** Shows only the mosaics of this state (and those of every state). */
	void SetWorldState(FName State);

	int32 Num() const { return Invaders.Num(); }
	int32 NumFound() const;
	const TArray<FMonumentsInvader>& GetInvaders() const { return Invaders; }
	int32 IndexOf(const FString& Name) const;

	/** Whether the mosaic would count as found from this eye now; Why says what stops it. */
	bool CanSee(int32 Index, const FVector& Eye, bool bCheckScreen, FString* Why = nullptr) const;
	/** The mosaics of the current state that can be seen from Eye at any distance (within MaxDistance cm), for the
	 * check that none shows from the start. */
	TArray<int32> VisibleFrom(const FVector& Eye, float MaxDistance) const;

	/** Forget every find (and save that, if bSave). */
	void ResetFound(bool bSave);

	/** No saving or loading of finds (tests). */
	bool bPersist = true;
	/** Counts finds only while true (off during the game's own camera moves). */
	bool bFinding = true;
	float FindRadius = 500.0f;     // cm
	float FacingMin = 0.15f;       // cosine between the mosaic's normal and the way to the eye
	float ScreenMargin = 0.04f;    // share of the screen at each edge where a mosaic does not count yet
	FString SlotName = TEXT("MonumentsInvaders");
	FString MeshPath = TEXT("/Game/Invaders/");   // where SM_Invader_<design> are

	// read by the HUD
	FString LastFound;
	double LastFoundTime = -1000.0;
	DECLARE_MULTICAST_DELEGATE_TwoParams(FOnFound, int32 /*Index*/, int32 /*Found so far*/);
	FOnFound OnFound;

private:
	void MarkFound(int32 Index);
	void Save() const;
	void Chime();

	TArray<FMonumentsInvader> Invaders;
	FName WorldState;
	UPROPERTY()
	TArray<TObjectPtr<UStaticMeshComponent>> Meshes;
};
