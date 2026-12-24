// The ghost crowd: every spectator is one instance of a small card; the material does all the movement.
// Seats come from Content/Data/seats.bin (tools/export_seats.py): float32 x, y, z, yaw, tier, random in
// Unreal centimetres and degrees. No card ticks, casts shadows, collides or enters Lumen or ray tracing.
//
// Two looks, by what the content build left in place (ue/scripts/build_scene.py, CROWD_LOOK):
//
// The full look (default): real figures, by the user's decision of 2026-12-16 no longer ghosts (the names stay).
// Content/Data/crowd_figures.txt lists the figures (blender/crowd_mh.py): a number and a class each (0 senator,
// 1 knight, 2 citizen in the toga, 3 tunic, 4 dark cloak, 5 woman, 6 standing room). Each seat gets its class
// here, once, by the seating law (senators on the podium, knights in the rows behind, citizens above, the poor
// in dark cloaks higher still, the women in the wooden gallery, the rest standing on the roof), and one of that
// class's figures. Content/Data/crowd_places.bin (tools/crowd_places.py) says how they really sit: in groups,
// off their grid places, turned to one another, with places left empty. A card shows its figure as a picture
// from the camera's side; the material picks the picture, moves it and stands the figure up.
//
// Near the visitor a card is flat, so the nearest seats, up to Colosseum.CrowdNearMax of them within CrowdNearReach (Mac 400 within 16 m, web 200 within 8 m), get the figure
// itself as a mesh (/Game/Runtime/Crowd/Fig<number>_<state>, state 0 at rest, 1 cheering), changing over with
// their cards up to the farthest seat given a mesh; the meshes cast shadows. A spectator rising: the mesh at rest
// moves on to the pose half way up, where the cheering one takes over in the same pose (at cheer 0.5) and moves on
// to its own (the card changes picture there and grows from a crouch): each seat in its own time (0.3-0.6 s) and a
// little after the mood has passed it (up to MaxDelay), cards and meshes alike.
//
// The crowd's clock (sway, gestures, the mood's easing, rising): the film's own (SetFilmClock, from
// AColosseumGameMode) when the film renders, so that two renders of a frame match; the world's in the game.
//
// The old look (CROWD_LOOK=0: no crowd_figures.txt): eight capsule figures by tier (KindFor), their cards
// and glass meshes /Game/Runtime/Ghost<kind>.
//
// The mood the arena sets (SetMood) jumps with every blow. The crowd follows it eased: the materials get a
// quick and a slow follower of the excitement, and each seat reads its own mix of the two, so a blow
// spreads through the stands over a second or two instead of flipping them in one frame.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ColosseumCrowd.generated.h"

class UInstancedStaticMeshComponent;
class UMaterialInstanceDynamic;
class UMaterialInterface;

UCLASS()
class COLOSSEUM_API AColosseumCrowd : public AActor
{
	GENERATED_BODY()

public:
	AColosseumCrowd();

	void SetShown(bool bShown);
	/** Test modes (the view tour): whether the near figures are placed for where the camera now is: the same seats
	 * for the last frames, the camera still. True when no near figures are shown. Why: what is pending. */
	bool IsNearSettled(FString* Why) const;
	/** 1, 2 or 3: half, three quarters or all of the crowd. */
	void SetQuality(int32 InQuality);
	/** How much the whole crowd cheers (0-1), and a wave of cheering at an azimuth round the arena
	 * (radians, Unreal's atan2(y, x)) with its strength (0-1). The crowd follows these eased. */
	void SetMood(float Excitement, float WaveAngle, float WaveStrength);
	/** The film's clock (seconds from its first frame, negative in the warm-up) and frame: the crowd then lives by
	 * these instead of the engine's time. */
	void SetFilmClock(float Seconds, int32 Frame);

	/** The old look's seated kind of figure (crowd_figures.py) for a seat's random value and tier. */
	static int32 KindFor(float Random, int32 Tier);
	/** The full look's class for a seat: 0 senator ... 6 standing room. */
	static int32 ClassFor(float Random, int32 Tier, float Height);

protected:
	virtual void BeginPlay() override;

public:
	virtual void Tick(float DeltaSeconds) override;

private:
	void ApplyVisibility();
	void UpdateNear(float DeltaSeconds);
	void BuildNearOld();
	void BuildNearFull(UMaterialInterface* Base);
	float CheerOf(float Random, float Azimuth, float Lag, int32 Class) const;
	void UpdateKept(const FVector& Camera, float Scale, float MeshFade, float DeltaSeconds);
	void UpdateGrooms(const TArray<TPair<float, int32>>& Found, const TArray<float>& Cheers, float DeltaSeconds);
	// crowd40: the seats shown as meshes by their faces' size on the screen (the full look); fills Found with them
	void PickBySize(const FVector& Camera, const FRotator& View, float Fov, const FVector2D& ViewSize, float DeltaSeconds,
		TArray<TPair<float, int32>>& Found);

	struct FNearSeat
	{
		FVector Pos;
		float Yaw, Random, Azimuth, Size, Lag;
		int32 Kind, Share, Class;     // Kind: the old look's kind, or the full look's place in the list of figures
		bool bMirror;                 // the full look: the figure's mirror image
		float Drop;                   // the full look: how much deeper the step below the seat is than the figures' 0.44 m (m)
		int32 Group = -1, Instance = -1;   // its card: the component in Groups and the instance in it
	};
	TArray<FNearSeat> AllSeats;
	TMap<FIntPoint, TArray<int32>> SeatCells;    // seats by 3 m square, for the near figures
	UPROPERTY()
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> NearKinds;   // old look: one per kind; full look: two per figure (rest, cheering)
	UPROPERTY()
	TArray<TObjectPtr<UMaterialInstanceDynamic>> NearMaterials;
	TMap<int32, float> CardPrevStale;             // cards whose kept code changed last frame, and that code: their previous is written again
	TSet<int32> NearPrevStale;                    // near figures whose weight changed last frame: their previous weight is written again
	TArray<TPair<int32, float>> NearShown;       // component * seats + seat of each near figure and its weight, as last placed
	uint32 NearSeatsHash = 0;                     // the near seats of the last update, and since how many frames they and
	int32 NearSteadyFrames = 0;                   // the camera stayed (IsNearSettled; read by test modes only)
	FVector NearCamera = FVector::ZeroVector;
	uint64 NearFrame = 0;

	// The front rows' grooms (the Mac by default since 2026-12-22, -ColosseumCrowdNoGrooms without; not on the web): the few figures at rest
	// nearest the camera get the MetaHuman library's beard, brows and (men) short hair, re-rooted onto their own faces
	// (blender/crowd_grooms.py), as groom components at their seats. Their sway eases off first (GroomEase, given to the
	// mesh as weight 1 + ease), then the groom shows and the texture's beard and brows go (crowd_look.py).
	bool bGrooms = false;
	UPROPERTY()
	TArray<TObjectPtr<class UGroomAsset>> FigureGrooms;          // per figure in the list (null: none)
	UPROPERTY()
	TMap<int32, TObjectPtr<class UGroomComponent>> GroomShown;  // seat: its groom
	TMap<int32, float> GroomEase;                                // seat: 0-1
	// -ColosseumCrowdMHHeads (a sample beside the grooms, 2026-12-22): the same few figures get a MetaHuman preset's head
	// fitted to theirs (blender/crowd_mhheads.py: /Game/Runtime/MHHeads/SM_Fig<NN>_MH, its grooms GR_MHFig<NN>); the
	// mesh is given 3 + ease, and hides its own head above the head's cut (the head mesh's sockets Cut and CutN)
	bool bMHHeads = false;
	UPROPERTY()
	TArray<TObjectPtr<class UStaticMesh>> FigureHeads;           // per figure in the list (null: none)
	// -ColosseumCrowdFaceTest: both sets loaded, and the console's Colosseum.CrowdFaces 0/1/2 (none, grooms, MetaHuman
	// heads) switches between them in one run (face sheet stills by "exec" lines in the view file)
	UPROPERTY()
	TArray<TObjectPtr<class UGroomAsset>> FigureGroomsPlain;
	UPROPERTY()
	TArray<TObjectPtr<class UGroomAsset>> FigureGroomsMH;
	// a veiled figure's rest mesh with its veil draped onto the MetaHuman head (blender/crowd_veils.py:
	// /Game/Runtime/MHHeads/SM_Fig<NN>_Rest): its own component (index into NearKinds, or -1), used on the seats that
	// show the head; every other seat keeps the figure's own rest mesh
	TArray<int32> FigureRestKind;
	int32 FaceMode = -1;
	static void GroomColour(class UGroomComponent* G, float Random);
	int32 ForcedFig = -1;           // Colosseum.CrowdFig: the figure every near seat is given (-1: none)
	TArray<int32> KindOwn;          // the seats' own figures while one is forced
	UPROPERTY()
	TMap<int32, TObjectPtr<class UStaticMeshComponent>> HeadShown;
	// how many and how near: Colosseum.CrowdGroomMax / CrowdGroomReach (ColosseumCrowd.cpp, crowd40: 16 within 10 m, in view first)
	static constexpr float GroomEaseTime = 0.6f;                 // s

	// the full look's figures: number (for the assets' names) and class, in the atlas's order
	TArray<int32> FigureNumber, FigureClass;
	TArray<TArray<int32>> FiguresOfClass;
	bool bFull = false;

	// the mood: what the arena set, and what the crowd shows
	float MoodExcitement = 0.1f, MoodWaveAngle = 0.0f, MoodWaveStrength = 0.0f;
	float ShownQuick = 0.1f, ShownSlow = 0.1f, ShownWave = 0.0f;
	// The mood shown over the last second, as MoodSamples samples MoodStep apart (0: now), for the materials and
	// CheerOf. Each seat reads it MaxDelay x its own share late; how far it has risen (or sat down) is how long ago
	// that mood passed its threshold, against its own rise time (0.3-0.6 s). So every seat rises in its own time
	// whatever the mood does, and under a steady mood nobody is caught half way.
	struct FMoodSample
	{
		float Time, Quick, Slow, WaveAngle, Wave;
	};
	static constexpr int32 MoodSamples = 12;
	static constexpr float MoodStep = 0.1f;
	static constexpr float MaxDelay = 0.45f;     // + the longest rise (0.6 s) must stay within the samples (1.1 s)
	FMoodSample MoodAgo[MoodSamples];
	TArray<FMoodSample> MoodHistory;             // every tick's, over the last MoodSamples x MoodStep
	// the crowd's clock: the film's (bFilmClock) or the world's
	bool bFilmClock = false;
	double Clock = 0.0, ClockWas = 0.0, FilmSeconds = 0.0;
	float ClockStep = 1.0f / 30.0f;              // the crowd's clock over the last frame (s), for the rises' rates
	int32 FilmFrame = 0;
	bool bFilmClockSet = false;
	bool bMoodSet = false;
	// Close spectators (2026-12-19, UpdateKept): the seats near the camera, by their shown cheer. A card there keeps its
	// pose (the material reads it from the card's last custom float, as cheer + 1; 0: its own rule, CHEER_HLSL), a near
	// mesh rises or sits slowly, and once the camera has gone the card catches up with its own rule.
	TMap<int32, float> Kept;
	TMap<int32, float> KeptSent;                 // what the cards were last given (seat: 4 x swap step + cheer + 1)
	// crowd40, the full look: the seats changing to or from their meshes and those shown as meshes, by the step of the
	// hand-over (0-8: the card's plane coming back to its seat over Colosseum.CrowdSwapTime, 8: the mesh shown), and
	// each meshed seat's priority and face height on the screen (px) for the grooms
	TMap<int32, float> SwapStep;
	TMap<int32, float> SeatPriority;
	TMap<int32, float> SeatFacePx;
	// PickBySize's and UpdateNear's working lists, kept so that a frame allocates nothing
	TArray<TPair<float, int32>> RankedSeats;
	TArray<TPair<float, int32>> FoundSeats;
	TSet<int32> WantedSeats;
	TMap<int32, int32> SeatBank;                 // each meshed seat's level of detail (the bank of NearKinds)
	static constexpr int32 NearLodBanks = 4;     // NearKinds: the components as built, then the same at LOD1, LOD2, LOD3
	int32 NearBase = 0;                          // how many components a bank has
	int32 NearShadowSet = -1;                    // Colosseum.CrowdNearShadow as last applied
	float PickTanX = 0.0f, PickTanY = 0.0f;     // the picture's half-width and half-height over its distance (UpdateNear)
	int32 DebugShowSet = 0;                      // Colosseum.CrowdDebugShow as last applied
	float Solid = 1.0f;

	UPROPERTY()
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> Groups;
	TArray<int32> GroupShare;

	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> Material;

	int32 Seats = 0;
	int32 Quality = 3;
	bool bShown = false;
};
