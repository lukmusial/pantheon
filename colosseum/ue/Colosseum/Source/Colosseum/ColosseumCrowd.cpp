#include "ColosseumCrowd.h"
#include "ColosseumArena.h"

#include "GroomAsset.h"
#include "GroomComponent.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMeshSocket.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture.h"
#include "Engine/World.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LocalPlayer.h"
#include "SceneView.h"
#include "GameFramework/GameModeBase.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

// crowd38 face test (-ColosseumCrowdFaceTest), registered at load so a view file's first "exec" lines find them
static TAutoConsoleVariable<int32> CVarCrowdFaces(TEXT("Colosseum.CrowdFaces"), -1,
	TEXT("crowd38 face test (-ColosseumCrowdFaceTest): 0 the figures' own heads, 1 grooms, 2 MetaHuman heads; -1 the command line's"));
static TAutoConsoleVariable<int32> CVarCrowdFig(TEXT("Colosseum.CrowdFig"), -1,
	TEXT("crowd38 face test (-ColosseumCrowdFaceTest): every near seat given this figure number; -1 their own"));
// crowd40: which seats are meshes and which get grooms (read every frame, so a view file's "exec" lines can compare
// them in one run). The full look picks them by the size of their faces on the screen (the user, 2026-12-23: detail by
// on-screen size): every seat in view whose face is at least CrowdMeshPx high (12 px) is a mesh, then the larger ones
// down to CrowdMeshPxMin (5 px: from the arena floor the podium and the ima cavea's first rows to about 30 m), within
// the budget (CrowdNearMax: 800 on the Mac, 200 on the web), the largest and nearest the middle of the frame first, each
// at a level of detail by its face (CrowdLodPx: LOD0 from 200 px, LOD1 from 88, LOD2 from 38); groomed are the meshed
// ones at rest from CrowdGroomPx (30 px), at most CrowdGroomMax (12). So the zoom (22 degrees held, the wheel to 6) brings the heads and
// grooms in on what the visitor looks at. Seats out of view count only within 4 m. The old look keeps the distance
// rule (CrowdNearReach). The web has a smaller budget and no grooms.
#if PLATFORM_WASM
static constexpr float NearReachDefault = 8.0f;
static constexpr int32 NearMaxDefault = 200;
#else
static constexpr float NearReachDefault = 16.0f;
static constexpr int32 NearMaxDefault = 800;
#endif
static TAutoConsoleVariable<int32> CVarEngineClock(TEXT("Colosseum.CrowdEngineClock"), 1,
	TEXT("1: the crowd's materials run on the engine's game time plus an offset, so their sway has motion vectors; 0: on a parameter, as before (crowd40)"));
static TAutoConsoleVariable<int32> CVarBySize(TEXT("Colosseum.CrowdBySize"), 1,
	TEXT("1: the full look's meshes and grooms by the faces' size on the screen; 0: the nearest within CrowdNearReach and CrowdGroomReach (crowd40)"));
static TAutoConsoleVariable<float> CVarMeshPx(TEXT("Colosseum.CrowdMeshPx"), 12.0f,
	TEXT("face height on the screen (px) from which every seat in view is a mesh, within the budget (crowd40)"));
static TAutoConsoleVariable<float> CVarMeshPxMin(TEXT("Colosseum.CrowdMeshPxMin"), 5.0f,
	TEXT("face height (px) down to which the rest of the budget goes, the largest first (crowd40)"));
static TAutoConsoleVariable<float> CVarGroomPx(TEXT("Colosseum.CrowdGroomPx"), 30.0f,
	TEXT("face height (px) from which a meshed seat at rest gets its groom (crowd40)"));
static TAutoConsoleVariable<float> CVarSwapTime(TEXT("Colosseum.CrowdSwapTime"), 0.25f,
	TEXT("seconds in which a card comes back to its seat before its mesh takes over, and goes out again after (crowd40)"));
static TAutoConsoleVariable<float> CVarNearReach(TEXT("Colosseum.CrowdNearReach"), NearReachDefault,
	TEXT("with CrowdBySize 0 or the old look: metres within which the nearest seats are meshes (crowd40)"));
static TAutoConsoleVariable<int32> CVarNearMax(TEXT("Colosseum.CrowdNearMax"), NearMaxDefault,
	TEXT("at most this many seats shown as meshes (crowd40; Mac 800, web 200; -ColosseumNearMax=<n> sets it at the start)"));
static TAutoConsoleVariable<float> CVarGroomReach(TEXT("Colosseum.CrowdGroomReach"), 10.0f,
	TEXT("with CrowdBySize 0: metres within which seats at rest get strand grooms (crowd40)"));
static TAutoConsoleVariable<float> CVarLodPx(TEXT("Colosseum.CrowdLodPx"), 2.5f,
	TEXT("scale on the face heights (80, 35, 15 px) above which a meshed seat is drawn at LOD0, LOD1, LOD2 (crowd40)"));
static TAutoConsoleVariable<int32> CVarDebugShow(TEXT("Colosseum.CrowdDebugShow"), 0,
	TEXT("0: all; 1: the cards only; 2: the meshes and grooms only (crowd40, to look)"));
static TAutoConsoleVariable<int32> CVarProbe(TEXT("Colosseum.CrowdProbe"), 0,
	TEXT("1: log once every seat whose head is in the frame, with its place on the screen (crowd40, to look)"));
static TAutoConsoleVariable<int32> CVarNearShadow(TEXT("Colosseum.CrowdNearShadow"), 1,
	TEXT("1: the near figures cast shadows; 0: not (crowd40, to measure; -ColosseumCrowdNoShadow sets 0 at the start)"));
static TAutoConsoleVariable<int32> CVarGroomMax(TEXT("Colosseum.CrowdGroomMax"), 12,
	TEXT("at most this many groomed seats (crowd40)"));

namespace
{
	constexpr int32 Wedges = 20;
	constexpr int32 Tiers = 5;
	constexpr int32 Shares = 3;
	constexpr int32 Kinds = 8;                // the old look's figures
	constexpr int32 Classes = 7;              // the full look's classes
	// a card's custom data: random, figure (old look: kind), yaw (radians), class (old look: tier), azimuth (radians),
	// size, how late the seat follows the mood (0-1), and the full look's drop (how much deeper the step below the
	// seat is than the figures' 0.44 m, in metres: the materials draw a seated figure's legs out to it), and the full
	// look's kept cheer + 1 of a seat near the camera (0: the card follows its own rule; AColosseumCrowd::UpdateKept)
	constexpr int32 CardFloats = 10;          // ... float 8 the kept code, 9 how fast its kept cheer changes per second (crowd40)
	constexpr int32 KeptFloat = 8;
	constexpr int32 NearFloats = 7;           // a near figure's: random, class (old look: kind), weight, size, yaw (radians), drop,
	                                          // and how fast its weight changes, per second of the crowd's clock (crowd40: the
	                                          // rise's motion vectors, crowd_look.py near_material)
	// The full look: no two seats this close (cm) show the same figure, as far as the class's figures allow
	constexpr float SameFaceApart = 200.0f;
	constexpr float CellSize = 300.0f;
	// the near reach (cm): Colosseum.CrowdNearReach, kept within the seat cells' search
	float NearReachNow() { return FMath::Clamp(CVarNearReach.GetValueOnGameThread(), 2.0f, 30.0f) * 100.0f; }

	FIntPoint CellOf(const FVector& P) { return FIntPoint(FMath::FloorToInt(P.X / CellSize), FMath::FloorToInt(P.Y / CellSize)); }

	int32 CheeringKind(int32 Kind) { return Kind == 6 ? 7 : (Kind == 0 ? 1 : 3); }

#if PLATFORM_WASM
	// The browser version reads its copies of the seat files from Content/WebData (tools/web_phys.py): the same bytes
	// with byte k of record i stored at k * records + i, which the pak's compression packs far tighter. Read
	// Content/WebData/<Name> into Bytes in the original record order; false if the copy is missing or does not fit.
	bool LoadWebRecords(TArray<uint8>& Bytes, const TCHAR* Name, int32 Stride)
	{
		TArray<uint8> Planes;
		if (Stride <= 0 || !FFileHelper::LoadFileToArray(Planes, *(FPaths::ProjectContentDir() / TEXT("WebData") / Name), FILEREAD_Silent)
			|| Planes.Num() % Stride != 0)
		{
			return false;
		}
		const int32 Records = Planes.Num() / Stride;
		Bytes.SetNumUninitialized(Planes.Num());
		for (int32 k = 0; k < Stride; ++k)
		{
			const uint8* Plane = Planes.GetData() + int64(k) * Records;
			for (int32 i = 0; i < Records; ++i)
			{
				Bytes[int64(i) * Stride + k] = Plane[i];
			}
		}
		return true;
	}
#endif

	struct FSeat
	{
		float X, Y, Z, Yaw, Tier, Random;
	};

	float Follow(float Shown, float Target, float Dt, float Seconds) { return Shown + (Target - Shown) * (1.0f - FMath::Exp(-Dt / Seconds)); }
}

AColosseumCrowd::AColosseumCrowd()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

int32 AColosseumCrowd::KindFor(float Random, int32 Tier)
{
	// 0 toga, 2 tunic, 4 hooded cloak, 5 standing at rest, 6 woman (seated kinds of crowd_figures.py)
	const float R = FMath::Frac(Random * 7.31f + 0.17f);
	switch (Tier)
	{
	case 0:  return R < 0.92f ? 0 : 2;                          // the podium and the first tier: senators and knights
	case 1:  return R < 0.50f ? 0 : (R < 0.82f ? 2 : 4);
	case 2:  return R < 0.15f ? 0 : (R < 0.65f ? 2 : 4);
	case 3:  return R < 0.88f ? 6 : 2;                          // the wooden gallery: the women
	default: return 5;                                          // standing room on the roof
	}
}

int32 AColosseumCrowd::ClassFor(float Random, int32 Tier, float Height)
{
	// The seating law (reference/audience.md): 0 senators on the podium's chairs, 1 knights in the first tier behind
	// them, 2 citizens in the toga in the second, with 3 men in the tunic and 4 the poor in dark cloaks more and more
	// towards the top, 5 the women in the wooden gallery, 6 standing room on its roof.
	const float R = FMath::Frac(Random * 7.31f + 0.17f);
	switch (Tier)
	{
	case 0:  return Height < 470.0f ? 0 : (R < 0.90f ? 1 : 2);
	case 1:  return R < 0.62f ? 2 : (R < 0.85f ? 3 : 4);
	case 2:  return R < 0.10f ? 2 : (R < 0.55f ? 3 : 4);
	case 3:  return R < 0.86f ? 5 : (R < 0.95f ? 3 : 4);
	default: return 6;
	}
}

float AColosseumCrowd::CheerOf(float Random, float Azimuth, float Lag, int32 Class) const
{
	// How much a spectator cheers now: the cards' rule (build_scene.py: crowd_material for the old look, CHEER_HLSL
	// for the full one, worked out the same way here). Each seat follows its own mix of the quick and the slow mood,
	// read a little late (Delay); how far it has risen is how long ago that mood passed its threshold, against its
	// own rise time (Rise). The mood runs straight between the samples (MoodAgo, MoodStep apart).
	const FMoodSample& M0 = MoodAgo[0];
	const float Threshold = FMath::Frac(Random * 31.7f);
	if (!bFull)
	{
		const float W = M0.Wave * FMath::Pow(FMath::Max(0.0f, FMath::Cos(Azimuth - M0.WaveAngle)), 10.0f);
		return FMath::Clamp((M0.Quick * 1.15f + W - Threshold) * 5.0f, 0.0f, 1.0f);
	}
	if (FMath::Frac(Random * 13.9f + 0.47f) < (Class == 0 ? 0.34f : 0.22f))
	{
		return 0.0f;                         // one in five keeps his seat whatever happens, of the senators one in three
	}
	const float Delay = MaxDelay * FMath::Frac(Random * 37.3f + 0.13f);
	const float Rise = 0.30f + 0.30f * FMath::Frac(Random * 59.1f + 0.71f);
	auto Mood = [&](int32 k)
	{
		const FMoodSample& M = MoodAgo[k];
		return (FMath::Lerp(M.Quick, M.Slow, Lag) - 0.1f) * 1.28f + M.Wave * FMath::Pow(FMath::Max(0.0f, FMath::Cos(Azimuth - M.WaveAngle)), 10.0f);
	};
	const float K = FMath::Clamp(Delay / MoodStep, 0.0f, MoodSamples - 1.001f);
	const int32 I = FMath::FloorToInt(K);
	float PrevAge = Delay;
	float PrevMood = FMath::Lerp(Mood(I), Mood(I + 1), K - I);
	const bool bAbove = PrevMood > Threshold;
	float Since = -1.0f;
	for (int32 k = 1; k < MoodSamples; ++k)
	{
		const float Age = k * MoodStep;
		if (Age <= PrevAge)
		{
			continue;
		}
		const float M = Mood(k);
		if ((M > Threshold) != bAbove)
		{
			Since = PrevAge + (Threshold - PrevMood) / (M - PrevMood) * (Age - PrevAge) - Delay;
			break;
		}
		PrevAge = Age;
		PrevMood = M;
	}
	if (Since < 0.0f)
	{
		return bAbove ? 1.0f : 0.0f;
	}
	const float Gone = FMath::Clamp(Since / Rise, 0.0f, 1.0f);
	return bAbove ? Gone : 1.0f - Gone;
}

void AColosseumCrowd::BeginPlay()
{
	Super::BeginPlay();
	// the film: the game mode sets the crowd's clock each frame (SetFilmClock), so the crowd ticks after it
	FString FilmFile;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilm="), FilmFile))
	{
		if (AGameModeBase* Mode = GetWorld()->GetAuthGameMode())
		{
			AddTickPrerequisiteActor(Mode);
		}
	}
	UStaticMesh* Card = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Runtime/CrowdCard.CrowdCard"));
	UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_Crowd.M_Crowd"));
	FString File = TEXT("seats.bin");
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumSeats="), File);   // another seat file, for stress tests
	TArray<uint8> Bytes;
#if PLATFORM_WASM
	const bool bRead = (File == TEXT("seats.bin") && LoadWebRecords(Bytes, TEXT("seats.bin"), sizeof(FSeat)))
		|| FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectContentDir() / TEXT("Data") / File));
#else
	const bool bRead = FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectContentDir() / TEXT("Data") / File));
#endif
	if (!Card || !Base || !bRead)
	{
		UE_LOG(LogTemp, Error, TEXT("Colosseum: crowd not built (card %d, material %d, seats %d)"), Card != nullptr, Base != nullptr, bRead);
		return;
	}
	// the full look's figures: "<number> <class>" a line, in the atlas's order
	TArray<FString> Lines;
	FiguresOfClass.SetNum(Classes);
	if (FFileHelper::LoadFileToStringArray(Lines, *(FPaths::ProjectContentDir() / TEXT("Data") / TEXT("crowd_figures.txt"))))
	{
		for (const FString& Line : Lines)
		{
			TArray<FString> W;
			if (Line.ParseIntoArrayWS(W) == 2)
			{
				const int32 Class = FMath::Clamp(FCString::Atoi(*W[1]), 0, Classes - 1);
				FiguresOfClass[Class].Add(FigureNumber.Num());
				FigureNumber.Add(FCString::Atoi(*W[0]));
				FigureClass.Add(Class);
			}
		}
	}
	bFull = FigureNumber.Num() > 0;
	if (bFull)
	{
		// knights and citizens wear the same toga: each of the two classes also draws on the other's figures, its own
		// counted twice (more faces in the lower tiers, where one sees them best)
		const TArray<int32> Knights = FiguresOfClass[1], Citizens = FiguresOfClass[2];
		FiguresOfClass[1].Append(Knights);
		FiguresOfClass[1].Append(Citizens);
		FiguresOfClass[2].Append(Citizens);
		FiguresOfClass[2].Append(Knights);
		// a class without a figure of its own borrows its neighbour's (a partial build)
		for (int32 c = 0; c < Classes; ++c)
		{
			for (int32 d = 1; FiguresOfClass[c].IsEmpty() && d < Classes; ++d)
			{
				for (int32 o : {c - d, c + d})
				{
					if (FiguresOfClass.IsValidIndex(o) && !FiguresOfClass[o].IsEmpty() && FiguresOfClass[c].IsEmpty())
					{
						FiguresOfClass[c] = FiguresOfClass[o];
					}
				}
			}
		}
	}
	Material = UMaterialInstanceDynamic::Create(Base, this);
	// -ColosseumCrowdGlow= / -ColosseumCrowdOpacity=: try the cards' look without a content build
	float Tune = 0.0f;
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdGlow="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("Glow"), Tune);
	}
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdOpacity="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("Opacity"), Tune);
	}
	// -ColosseumCrowdLegs=0: the cards' legs left in the seat's stone before the hand-over, as before 2026-12-18 (crowd_look.py)
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdLegs="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("Legs"), Tune);
	}
	// -ColosseumCrowdCheer=<0-1>: the cards too held at that stage of the rise (stills of the rise, as the near figures)
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdCheer="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("HeldCheer"), Tune);
	}
	// -ColosseumCrowdWarp=0: a rising card's pictures not moved towards the figure's pose between them (crowd_look.py)
	if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdWarp="), Tune))
	{
		Material->SetScalarParameterValue(TEXT("Warp"), Tune);
	}
	// -ColosseumCrowdSolid=: the full look's figures thinned to this share of their pixels (1: whole), cards and near figures
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdSolid="), Solid);
	Material->SetScalarParameterValue(TEXT("Solid"), Solid);
	const FSeat* Data = reinterpret_cast<const FSeat*>(Bytes.GetData());
	Seats = Bytes.Num() / sizeof(FSeat);
	// How the full look's audience really sits (tools/crowd_places.py): per seat a shift along the row and fore and
	// aft (cm), a turn (degrees) and whether the place is empty. -ColosseumCrowdGrid: everyone on his grid place.
	// Since 2026-12-18 also the drop of the tread under the feet (m), worked out there for each place (the front row
	// of the first tier stands on the podium's step, 0.60 m down); a file without it takes the drop by tier. Since
	// 2026-12-22 also the lift (m): how far the figure sits above its place's height (the senators on the podium's
	// bisellia, 0.44 m); a file without it lifts no one.
	struct FPlace
	{
		float Along, Fore, Turn, Empty, Drop, Lift;
	};
	TArray<uint8> PlaceBytes;
	const uint8* PlacesOf = nullptr;
	int32 PlaceStride = 0;
	if (bFull && !FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdGrid")) && File == TEXT("seats.bin")
#if PLATFORM_WASM
		&& ((LoadWebRecords(PlaceBytes, TEXT("crowd_places.bin"), 24) && PlaceBytes.Num() == Seats * 24)
			|| (LoadWebRecords(PlaceBytes, TEXT("crowd_places.bin"), 20) && PlaceBytes.Num() == Seats * 20)
			|| FFileHelper::LoadFileToArray(PlaceBytes, *(FPaths::ProjectContentDir() / TEXT("Data") / TEXT("crowd_places.bin")), FILEREAD_Silent))
#else
		&& FFileHelper::LoadFileToArray(PlaceBytes, *(FPaths::ProjectContentDir() / TEXT("Data") / TEXT("crowd_places.bin")), FILEREAD_Silent)
#endif
		&& (PlaceBytes.Num() == Seats * 24 || PlaceBytes.Num() == Seats * 20 || PlaceBytes.Num() == Seats * 16))
	{
		PlacesOf = PlaceBytes.GetData();
		PlaceStride = PlaceBytes.Num() / Seats;
	}

	const int32 NumGroups = Wedges * Tiers * Shares;
	TArray<TArray<FTransform>> Places;
	TArray<TArray<float>> Custom;
	Places.SetNum(NumGroups);
	Custom.SetNum(NumGroups);
	for (int32 i = 0; i < Seats; ++i)
	{
		const FSeat& S = Data[i];
		const float Azimuth = FMath::Atan2(S.Y, S.X);
		const float Turn = (Azimuth + UE_PI) / UE_TWO_PI;
		const int32 Tier = FMath::Clamp(FMath::RoundToInt(S.Tier), 0, Tiers - 1);
		const float ShareRandom = FMath::Frac(S.Random * 91.7f + 0.33f);
		const int32 Share = ShareRandom < 0.5f ? 0 : (ShareRandom < 0.75f ? 1 : 2);
		const int32 Group = (FMath::Min(FMath::FloorToInt(Turn * Wedges), Wedges - 1) * Tiers + Tier) * Shares + Share;
		const float Size = 0.92f + 0.16f * FMath::Frac(S.Random * 17.0f);
		// the upper tiers hear and see a blow a little later, and everyone in his own time
		const float Lag = FMath::Clamp(0.10f + 0.60f * FMath::Frac(S.Random * 23.7f) + 0.07f * Tier, 0.0f, 1.0f);
		int32 Kind = KindFor(S.Random, Tier), Class = Tier;
		float Yaw = S.Yaw;
		FVector Pos(S.X, S.Y, S.Z);
		bool bMirror = false;
		float Drop = 0.0f;
		if (bFull)
		{
			Class = ClassFor(S.Random, Tier, S.Z);
			// the rows of the second and third tiers rise 0.54 m, the gallery's 0.40 (blender/grid.py), the figures' legs 0.44
			Drop = (Tier == 1 || Tier == 2) ? 0.10f : (Tier == 3 ? -0.04f : 0.0f);
			// half of those not in a toga are their figure's mirror image (the materials' rule; a toga lies over the left shoulder only)
			bMirror = Class > 2 && FMath::Frac(S.Random * 5.37f + 0.11f) > 0.5f;
			if (PlacesOf)
			{
				FPlace P{0.0f, 0.0f, 0.0f, 0.0f, Drop, 0.0f};
				FMemory::Memcpy(&P, PlacesOf + i * PlaceStride, PlaceStride);
				Drop = P.Drop;
				Pos.Z += P.Lift * 100.0f;
				if (P.Empty > 0.5f)
				{
					continue;                    // an empty place, at every quality
				}
				const float C = FMath::Cos(FMath::DegreesToRadians(S.Yaw)), Sn = FMath::Sin(FMath::DegreesToRadians(S.Yaw));
				Pos += FVector(Sn, -C, 0.0f) * P.Along + FVector(C, Sn, 0.0f) * P.Fore;      // to the figure's left, and towards the arena
				Yaw += P.Turn;
			}
		}
		if (bFull)
		{
			// The figure: the seat's own pick from its class, unless a seat close by (placed before it) already shows
			// that figure; then the next of the class that none close by shows, or failing that the one shown
			// farthest away. A row of ten heads seen from the next row has no face twice.
			const TArray<int32>& Of = FiguresOfClass[Class];
			const int32 Start = FMath::Min(FMath::FloorToInt(FMath::Frac(S.Random * 113.3f + 0.61f) * Of.Num()), Of.Num() - 1);
			TMap<int32, float> Nearest;
			const FIntPoint Here = CellOf(Pos);
			for (int32 dx = -1; dx <= 1; ++dx)
			{
				for (int32 dy = -1; dy <= 1; ++dy)
				{
					if (const TArray<int32>* Cell = SeatCells.Find(Here + FIntPoint(dx, dy)))
					{
						for (int32 j : *Cell)
						{
							const float D = FVector::Dist(AllSeats[j].Pos, Pos);
							if (D < SameFaceApart)
							{
								float& N = Nearest.FindOrAdd(AllSeats[j].Kind, D);
								N = FMath::Min(N, D);
							}
						}
					}
				}
			}
			Kind = Of[Start];
			float Best = -1.0f;
			for (int32 k = 0; k < Of.Num(); ++k)
			{
				const int32 Candidate = Of[(Start + k) % Of.Num()];
				const float* N = Nearest.Find(Candidate);
				const float Apart = N ? *N : SameFaceApart * 10.0f;
				if (Apart > Best)
				{
					Best = Apart;
					Kind = Candidate;
				}
				if (!N)
				{
					break;
				}
			}
		}
		Places[Group].Emplace(FRotator(0.0f, Yaw, 0.0f), Pos, FVector(Size));
		Custom[Group].Append({S.Random, static_cast<float>(Kind), FMath::DegreesToRadians(Yaw), static_cast<float>(Class), Azimuth, Size, Lag, Drop, 0.0f, 0.0f});
		SeatCells.FindOrAdd(CellOf(Pos)).Add(AllSeats.Num());
		AllSeats.Add({Pos, Yaw, S.Random, Azimuth, Size, Lag, Kind, Share, Class, bMirror, Drop});
		AllSeats.Last().Group = Group;                // the group's number for now: its component's index below
		AllSeats.Last().Instance = Places[Group].Num() - 1;
	}
	TArray<int32> GroupIndex;
	GroupIndex.Init(-1, NumGroups);
	for (int32 g = 0; g < NumGroups; ++g)
	{
		if (Places[g].IsEmpty())
		{
			continue;
		}
		GroupIndex[g] = Groups.Num();
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetupAttachment(RootComponent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Card);
		C->SetMaterial(0, Material);
		C->NumCustomDataFloats = CardFloats;
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDynamicIndirectLighting = false;
		C->bAffectDistanceFieldLighting = false;
		C->bVisibleInRayTracing = false;
		C->bReceivesDecals = false;
		C->SetVisibility(false);
		C->RegisterComponent();
		C->AddInstances(Places[g], false, true);
		for (int32 i = 0; i < Places[g].Num(); ++i)
		{
			C->SetCustomData(i, MakeArrayView(&Custom[g][i * CardFloats], CardFloats), false);
		}
		C->MarkRenderStateDirty();
		Groups.Add(C);
		GroupShare.Add(g % Shares);
	}
	for (FNearSeat& S : AllSeats)
	{
		S.Group = GroupIndex[S.Group];
	}
	if (UMaterialInterface* NearGhost = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_NearGhost.M_NearGhost")))
	{
		if (bFull)
		{
			BuildNearFull(NearGhost);
		}
		else
		{
			NearMaterials.Add(UMaterialInstanceDynamic::Create(NearGhost, this));
			BuildNearOld();
		}
	}
	UE_LOG(LogTemp, Log, TEXT("Colosseum: crowd of %d in %d groups, %s look, %d figures, %d near meshes"), Seats, Groups.Num(),
		bFull ? TEXT("full") : TEXT("old"), bFull ? FigureNumber.Num() : Kinds, NearKinds.Num());
	ApplyVisibility();
}

namespace
{
	UInstancedStaticMeshComponent* NearComponent(AActor* Owner, UStaticMesh* Mesh, UMaterialInterface* Mat)
	{
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(Owner);
		C->SetupAttachment(Owner->GetRootComponent());
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Mesh);
		C->SetMaterial(0, Mat);
		C->NumCustomDataFloats = NearFloats;
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDynamicIndirectLighting = false;
		C->bAffectDistanceFieldLighting = false;
		C->bVisibleInRayTracing = false;
		C->bReceivesDecals = false;
		return C;
	}
}

void AColosseumCrowd::BuildNearOld()
{
	for (int32 k = 0; k < Kinds; ++k)
	{
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Runtime/Ghost%d.Ghost%d"), k, k));
		if (!Mesh)
		{
			UE_LOG(LogTemp, Error, TEXT("Colosseum: near ghost %d missing"), k);
			NearKinds.Reset();
			break;
		}
		UInstancedStaticMeshComponent* C = NearComponent(this, Mesh, NearMaterials[0]);
		C->RegisterComponent();
		NearKinds.Add(C);
	}
}

void AColosseumCrowd::BuildNearFull(UMaterialInterface* Base)
{
	// the skin's fine relief and the heads at full detail (tools/crowd_heads.py), for the front rows' faces at a metre or
	// two and through the zoom; the Mac only (the web's paks leave them out: WasmPakFileRules.ini), and
	// -ColosseumCrowdPlainHeads: not, to compare
#if PLATFORM_WASM
	const bool bHeads = false;
#else
	const bool bHeads = !FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdPlainHeads"));
#endif
	UTexture* Detail = bHeads ? LoadObject<UTexture>(nullptr, TEXT("/Game/Runtime/Crowd/skin_detail.skin_detail"), nullptr, LOAD_NoWarn | LOAD_Quiet) : nullptr;
	bool bFaceTest = false;
#if !PLATFORM_WASM
	// strand grooms on the nearest seats by default on the Mac (the user's option 2, 2026-12-22; -ColosseumCrowdNoGrooms
	// without); MetaHuman heads only with -ColosseumCrowdMHHeads, and their assets are not cooked (DefaultGame.ini)
	bGrooms = !FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdNoGrooms"));
	bMHHeads = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdMHHeads"));
	bFaceTest = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdFaceTest"));
	bGrooms = bGrooms || bMHHeads;
#endif
	FigureGrooms.Init(nullptr, FigureNumber.Num());
	FigureGroomsPlain.Init(nullptr, FigureNumber.Num());
	FigureGroomsMH.Init(nullptr, FigureNumber.Num());
	FigureHeads.Init(nullptr, FigureNumber.Num());
	for (int32 f = 0; f < FigureNumber.Num(); ++f)
	{
		FVector CutP(0.0, 0.0, 1.0e6), CutN(0.0, 0.0, 1.0);
		if (bGrooms || bFaceTest)
		{
			FigureGroomsPlain[f] = LoadObject<UGroomAsset>(nullptr, *FString::Printf(TEXT("/Game/Runtime/Grooms/GR_Fig%02d.GR_Fig%02d"), FigureNumber[f], FigureNumber[f]),
				nullptr, LOAD_NoWarn | LOAD_Quiet);
		}
		if (bMHHeads || bFaceTest)
		{
			const int32 Nf = FigureNumber[f];
			FigureGroomsMH[f] = LoadObject<UGroomAsset>(nullptr, *FString::Printf(TEXT("/Game/Runtime/MHHeads/GR_MHFig%02d.GR_MHFig%02d"), Nf, Nf), nullptr, LOAD_NoWarn | LOAD_Quiet);
			FigureHeads[f] = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Runtime/MHHeads/SM_Fig%02d_MH.SM_Fig%02d_MH"), Nf, Nf), nullptr, LOAD_NoWarn | LOAD_Quiet);
			const UStaticMeshSocket* SP = FigureHeads[f] ? FigureHeads[f]->FindSocket(TEXT("Cut")) : nullptr;
			const UStaticMeshSocket* SN = FigureHeads[f] ? FigureHeads[f]->FindSocket(TEXT("CutN")) : nullptr;
			if (SP && SN)
			{
				CutP = SP->RelativeLocation;
				CutN = (SN->RelativeLocation - SP->RelativeLocation).GetSafeNormal();
			}
			else
			{
				FigureHeads[f] = nullptr;
			}
		}
		FigureGrooms[f] = bMHHeads ? FigureGroomsMH[f] : FigureGroomsPlain[f];
		const FString HeadName = FString::Printf(TEXT("/Game/Runtime/Crowd/Fig%02d_H.Fig%02d_H"), FigureNumber[f], FigureNumber[f]);
		UTexture* Head = bHeads ? LoadObject<UTexture>(nullptr, *HeadName, nullptr, LOAD_NoWarn | LOAD_Quiet) : nullptr;
		for (int32 State = 0; State < 2; ++State)
		{
			const FString Name = FString::Printf(TEXT("/Game/Runtime/Crowd/Fig%02d_%d"), FigureNumber[f], State);
			UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *(Name + TEXT(".") + FPaths::GetBaseFilename(Name)));
			// the figure's texture for both states (the MakeHuman figures, whose normals are the mesh's), or failing
			// that one of the state's own with its normals (the figures before them)
			const FString Shared = FString::Printf(TEXT("/Game/Runtime/Crowd/Fig%02d_C.Fig%02d_C"), FigureNumber[f], FigureNumber[f]);
			UTexture* Colour = LoadObject<UTexture>(nullptr, *Shared, nullptr, LOAD_NoWarn | LOAD_Quiet);
			UTexture* Normal = nullptr;
			if (!Colour)
			{
				Colour = LoadObject<UTexture>(nullptr, *(Name + TEXT("_C.") + FPaths::GetBaseFilename(Name) + TEXT("_C")), nullptr, LOAD_NoWarn | LOAD_Quiet);
				Normal = LoadObject<UTexture>(nullptr, *(Name + TEXT("_N.") + FPaths::GetBaseFilename(Name) + TEXT("_N")), nullptr, LOAD_NoWarn | LOAD_Quiet);
			}
			if (!Mesh || !Colour)
			{
				UE_LOG(LogTemp, Error, TEXT("Colosseum: near figure %s missing (mesh %d, colour %d)"), *Name, Mesh != nullptr, Colour != nullptr);
				NearKinds.Reset();
				NearMaterials.Reset();
				return;
			}
			UMaterialInstanceDynamic* M = UMaterialInstanceDynamic::Create(Base, this);
			M->SetTextureParameterValue(TEXT("Colour"), Colour);
			M->SetVectorParameterValue(TEXT("CutP"), FLinearColor(CutP));
			M->SetVectorParameterValue(TEXT("CutN"), FLinearColor(CutN));
			if (Normal)
			{
				M->SetTextureParameterValue(TEXT("Normal"), Normal);
			}
			if (Head)
			{
				M->SetTextureParameterValue(TEXT("Head"), Head);
				M->SetScalarParameterValue(TEXT("HeadOn"), 1.0f);
			}
			if (Detail)
			{
				M->SetTextureParameterValue(TEXT("SkinDetail"), Detail);
				M->SetScalarParameterValue(TEXT("DetailOn"), 1.0f);
			}
			M->SetScalarParameterValue(TEXT("State"), State);
			M->SetScalarParameterValue(TEXT("Solid"), Solid);
			NearMaterials.Add(M);
			UInstancedStaticMeshComponent* C = NearComponent(this, Mesh, M);
			// real figures sit in the scene's light: the near ones throw shadows (-ColosseumCrowdNoShadow: not, to measure)
			C->SetCastShadow(!FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdNoShadow")));
			C->RegisterComponent();
			NearKinds.Add(C);
		}
	}
	FigureRestKind.Init(-1, FigureNumber.Num());
	for (int32 f = 0; f < FigureNumber.Num() && (bMHHeads || bFaceTest); ++f)
	{
		UStaticMesh* Draped = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Runtime/MHHeads/SM_Fig%02d_Rest.SM_Fig%02d_Rest"),
			FigureNumber[f], FigureNumber[f]), nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (Draped && FigureHeads[f] && NearMaterials.IsValidIndex(f * 2))
		{
			UInstancedStaticMeshComponent* C = NearComponent(this, Draped, NearMaterials[f * 2]);
			C->SetCastShadow(!FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdNoShadow")));
			C->RegisterComponent();
			FigureRestKind[f] = NearKinds.Add(C);
		}
	}
	// crowd40: three more banks of the same components with their level of detail fixed (LOD1-3), which the size rule
	// fills by each seat's face on the screen (PickBySize). An instanced component takes one level for all its
	// instances from its bounds, and the hundreds of meshes the size rule spreads over the front rows made every one
	// of them LOD0 (36k triangles), drawn again for the velocities.
	NearBase = NearKinds.Num();
	for (int32 b = 1; b < NearLodBanks; ++b)
	{
		for (int32 k = 0; k < NearBase; ++k)
		{
			UInstancedStaticMeshComponent* Src = NearKinds[k];
			UInstancedStaticMeshComponent* C = NearComponent(this, Src->GetStaticMesh(), Src->GetMaterial(0));
			C->SetForcedLodModel(FMath::Min(b, Src->GetStaticMesh()->GetNumLODs() - 1) + 1);
			C->SetCastShadow(Src->CastShadow);
			C->RegisterComponent();
			NearKinds.Add(C);
		}
	}
}

void AColosseumCrowd::ApplyVisibility()
{
	const int32 Debug = CVarDebugShow.GetValueOnGameThread();
	for (int32 i = 0; i < Groups.Num(); ++i)
	{
		Groups[i]->SetVisibility(bShown && GroupShare[i] < Quality && Debug != 2);
	}
	for (UInstancedStaticMeshComponent* C : NearKinds)
	{
		C->SetVisibility(bShown && Debug != 1);
	}
	for (const TPair<int32, TObjectPtr<UGroomComponent>>& G : GroomShown)
	{
		if (G.Value)
		{
			G.Value->SetVisibility(bShown);
		}
	}
	for (const TPair<int32, TObjectPtr<UStaticMeshComponent>>& H : HeadShown)
	{
		if (H.Value)
		{
			H.Value->SetVisibility(bShown);
		}
	}
}

void AColosseumCrowd::SetShown(bool bInShown)
{
	bShown = bInShown;
	ApplyVisibility();
}

void AColosseumCrowd::SetQuality(int32 InQuality)
{
	Quality = FMath::Clamp(InQuality, 1, Shares);
	ApplyVisibility();
}

void AColosseumCrowd::SetMood(float Excitement, float WaveAngle, float WaveStrength)
{
	// -ColosseumExcitement=: hold the crowd at one excitement, for stills of it cheering
	static const float Held = [] { float V = -1.0f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumExcitement="), V); return V; }();
	Excitement = Held >= 0.0f ? Held : Excitement;
	MoodExcitement = Excitement;
	MoodWaveAngle = WaveAngle;
	MoodWaveStrength = WaveStrength;
	if (!bMoodSet)
	{
		// the first mood is taken as it is: nothing to ease from
		bMoodSet = true;
		ShownQuick = ShownSlow = Excitement;
		ShownWave = WaveStrength;
		MoodHistory.Reset();
		for (FMoodSample& M : MoodAgo)
		{
			M = {0.0f, Excitement, Excitement, WaveAngle, WaveStrength};
		}
	}
}

void AColosseumCrowd::SetFilmClock(float Seconds, int32 Frame)
{
	bFilmClock = true;
	FilmSeconds = Seconds;
	FilmFrame = Frame;
}

void AColosseumCrowd::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// The crowd's clock. In the film it is the film's own (the game mode sets it each frame before the crowd ticks):
	// the engine's time there depends on how many frames the levels took to load, which differs from run to run, and
	// so did the figures' sway (two renders of a frame differed by 8 levels on average in the low pass at 93 s).
	// In the game it is the world's time, as the materials' own Time was.
	float Dt;
	int32 Frame;
	if (bFilmClock)
	{
		if (!bFilmClockSet)
		{
			// from the world's time to the film's: the mood's samples start again (the followers go on)
			bFilmClockSet = true;
			Clock = ClockWas = FilmSeconds;
			MoodHistory.Reset();
		}
		ClockWas = Clock;
		Clock = FilmSeconds;
		Dt = FMath::Clamp(static_cast<float>(Clock - ClockWas), 0.0f, 0.1f);
		Frame = FilmFrame;
	}
	else
	{
		if (!bShown && !AColosseumArena::IsFilm())
		{
			// not shown: nothing to draw. The mood stands still with the arena; its samples move along with the
			// clock, so that shown again it goes on from there
			const double Then = Clock;
			ClockWas = Clock = GetWorld()->GetTimeSeconds();
			for (FMoodSample& M : MoodHistory)
			{
				M.Time += static_cast<float>(Clock - Then);
			}
			return;
		}
		ClockWas = Clock;
		Clock = GetWorld()->GetTimeSeconds();
		Dt = FMath::Min(DeltaSeconds, 0.1f);
		Frame = static_cast<int32>(GFrameCounter % 100000);
	}
	// The crowd follows the arena's mood eased: a blow raises the excitement at once (by 0.12 to 0.55), and shown as
	// it is a large part of the stands stood up within one frame. Two followers, a quick and a slow one; each seat
	// reads its own mix (its lag), so the cheering spreads over a second or two. The wave's strength is eased too.
	// (-ColosseumCrowdInstant: no easing and no time to rise, as it was.)
	static const bool bInstant = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdInstant"));   // as it was: for a before and after
	ShownQuick = bInstant ? MoodExcitement : Follow(ShownQuick, MoodExcitement, Dt, 0.9f);
	ShownSlow = bInstant ? MoodExcitement : Follow(ShownSlow, MoodExcitement, Dt, 2.4f);
	ShownWave = bInstant ? MoodWaveStrength : Follow(ShownWave, MoodWaveStrength, Dt, 0.7f);
	// the mood over the last second, sampled MoodStep apart for the materials (each seat reads it at its own delay)
	const float Now = static_cast<float>(Clock);
	if (MoodHistory.IsEmpty() || Dt > 0.0f)
	{
		MoodHistory.Add({Now, ShownQuick, ShownSlow, MoodWaveAngle, ShownWave});
	}
	else
	{
		MoodHistory.Last() = {Now, ShownQuick, ShownSlow, MoodWaveAngle, ShownWave};
	}
	int32 Old = 0;
	while (Old + 1 < MoodHistory.Num() && MoodHistory[Old + 1].Time <= Now - MoodStep * MoodSamples)
	{
		++Old;
	}
	if (Old > 0)
	{
		MoodHistory.RemoveAt(0, Old, EAllowShrinking::No);
	}
	int32 J = MoodHistory.Num() - 1;
	for (int32 k = 0; k < MoodSamples; ++k)
	{
		const float Then = Now - k * MoodStep;
		while (J > 0 && MoodHistory[J].Time > Then + 1e-4f)
		{
			--J;
		}
		const FMoodSample& A = MoodHistory[J];
		const FMoodSample& B = MoodHistory[FMath::Min(J + 1, MoodHistory.Num() - 1)];
		const float Part = (bInstant || B.Time <= A.Time) ? 0.0f : FMath::Clamp((Then - A.Time) / (B.Time - A.Time), 0.0f, 1.0f);
		const FMoodSample& Src = bInstant ? MoodHistory.Last() : A;
		MoodAgo[k] = bInstant ? Src : FMoodSample{Then, FMath::Lerp(A.Quick, B.Quick, Part), FMath::Lerp(A.Slow, B.Slow, Part),
			A.WaveAngle + FMath::FindDeltaAngleRadians(A.WaveAngle, B.WaveAngle) * Part, FMath::Lerp(A.Wave, B.Wave, Part)};
	}
	const float Seconds = static_cast<float>(FMath::Fmod(Clock, 3600.0));       // as the sway's phases: float time
	const float SecondsWas = static_cast<float>(FMath::Fmod(ClockWas, 3600.0));
	// the materials run on the engine's game time plus this (crowd_look.py crowd_clock), so that the velocity pass
	// sees the previous frame's time and the swaying figures get their motion vectors (crowd40)
	const float ClockOffset = Seconds - static_cast<float>(GetWorld()->GetTimeSeconds());
	ClockStep = FMath::Max(static_cast<float>(Clock - ClockWas), 1.0e-3f);      // the rates' step (UpdateNear, UpdateKept)
	const float EngineClock = CVarEngineClock.GetValueOnGameThread() != 0 ? 1.0f : 0.0f;
	if (Material)
	{
		Material->SetScalarParameterValue(TEXT("CrowdClockOffset"), ClockOffset);
		Material->SetScalarParameterValue(TEXT("CrowdEngineClock"), EngineClock);
		for (int32 k = 0; k < MoodSamples; ++k)
		{
			static const FName Names[MoodSamples] = {TEXT("Mood0"), TEXT("Mood1"), TEXT("Mood2"), TEXT("Mood3"), TEXT("Mood4"), TEXT("Mood5"),
				TEXT("Mood6"), TEXT("Mood7"), TEXT("Mood8"), TEXT("Mood9"), TEXT("Mood10"), TEXT("Mood11")};
			const FMoodSample& M = MoodAgo[k];
			Material->SetVectorParameterValue(Names[k], FLinearColor(M.Quick, M.Slow, M.WaveAngle, M.Wave));
		}
		Material->SetScalarParameterValue(TEXT("CrowdTime"), Seconds);
		Material->SetScalarParameterValue(TEXT("CrowdFrame"), static_cast<float>(((Frame % 173) + 173) % 173));
		// the old look's cards (build_scene.py: crowd_material) read the mood now only
		Material->SetScalarParameterValue(TEXT("Excitement"), ShownQuick);
		Material->SetScalarParameterValue(TEXT("WaveAngle"), MoodWaveAngle);
		Material->SetScalarParameterValue(TEXT("WaveStrength"), ShownWave);
	}
	for (UMaterialInstanceDynamic* M : NearMaterials)
	{
		M->SetScalarParameterValue(TEXT("CrowdTime"), Seconds);
		M->SetScalarParameterValue(TEXT("CrowdTimeWas"), SecondsWas);
		M->SetScalarParameterValue(TEXT("CrowdClockOffset"), ClockOffset);
		M->SetScalarParameterValue(TEXT("CrowdEngineClock"), EngineClock);
		M->SetScalarParameterValue(TEXT("CrowdFrame"), static_cast<float>(((Frame % 173) + 173) % 173));
	}
	if (bShown && NearKinds.Num() > 0)
	{
		UpdateNear(Dt);
	}
}

void AColosseumCrowd::UpdateNear(float DeltaSeconds)
{
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager)
	{
		return;
	}
	const FVector Camera = PC->PlayerCameraManager->GetCameraLocation();
	// Colosseum.CrowdNearShadow: the near figures' shadows on or off (to measure)
	static const bool bNoShadowSet = []() { if (FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdNoShadow"))) { CVarNearShadow->Set(0); } return true; }();
	(void)bNoShadowSet;
	const int32 DebugShow = CVarDebugShow.GetValueOnGameThread();
	if (DebugShow != DebugShowSet)
	{
		DebugShowSet = DebugShow;
		ApplyVisibility();
	}
	const int32 NearShadow = CVarNearShadow.GetValueOnGameThread() != 0 ? 1 : 0;
	if (NearShadow != NearShadowSet)
	{
		NearShadowSet = NearShadow;
		for (UInstancedStaticMeshComponent* C : NearKinds)
		{
			C->SetCastShadow(NearShadow != 0);
		}
	}
	TArray<TPair<float, int32>>& Found = FoundSeats;
	Found.Reset();
	FVector2D ViewSize(0.0, 0.0);
	if (GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->GetViewportSize(ViewSize);
	}
	const float Fov = PC->PlayerCameraManager->GetFOVAngle();
	// the picture's own projection, as the renderer gets it (the camera manager's field of view is not always the
	// picture's across: the coordinator saw cards left at both sides of the frame at zoom 11, 2026-12-23 evening)
	PickTanX = PickTanY = 0.0f;
	if (const ULocalPlayer* LP = PC->GetLocalPlayer())
	{
		if (GEngine && GEngine->GameViewport && GEngine->GameViewport->Viewport)
		{
			FSceneViewProjectionData Projection;
			if (LP->GetProjectionData(GEngine->GameViewport->Viewport, Projection))
			{
				const FMatrix& P = Projection.ProjectionMatrix;
				if (P.M[0][0] > 1.0e-3 && P.M[1][1] > 1.0e-3)
				{
					PickTanX = static_cast<float>(1.0 / P.M[0][0]);
					PickTanY = static_cast<float>(1.0 / P.M[1][1]);
				}
			}
		}
	}
	// crowd40: the full look picks its meshes by the faces' size on the screen (PickBySize), and tells each card
	// whether its mesh is shown; the old look, and Colosseum.CrowdBySize 0, the nearest within reach
	const bool bBySize = bFull && CVarBySize.GetValueOnGameThread() != 0;
	if (!bBySize && SwapStep.Num() > 0)
	{
		SwapStep.Reset();
		SeatPriority.Reset();
		SeatFacePx.Reset();
		SeatBank.Reset();
	}
	static const bool bLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdLog"));   // the hand-over per frame, to the log
	float Cut = 0.0f, Width = 0.0f;
	bool bInTransit = false;
	if (bBySize)
	{
		PickBySize(Camera, PC->PlayerCameraManager->GetCameraRotation(), Fov, ViewSize, DeltaSeconds, Found);
		for (const TPair<int32, float>& St : SwapStep)
		{
			bInTransit |= St.Value < 8.0f;
		}
		// every mesh shows wherever it is placed; the cards go by their seats' codes
		Cut = 1.0e8f;
	}
	else
	{
		// the nearest seats shown at this quality, within reach
		const float NearReach = NearReachNow();
		const FIntPoint Here = CellOf(Camera);
		const int32 Span = FMath::CeilToInt(NearReach / CellSize);
		for (int32 dx = -Span; dx <= Span; ++dx)
		{
			for (int32 dy = -Span; dy <= Span; ++dy)
			{
				if (const TArray<int32>* Cell = SeatCells.Find(Here + FIntPoint(dx, dy)))
				{
					for (int32 i : *Cell)
					{
						const float D = FVector::Dist(Camera, AllSeats[i].Pos);
						if (D < NearReach && AllSeats[i].Share < Quality)
						{
							Found.Emplace(D, i);
						}
					}
				}
			}
		}
		Found.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
		// The hand-over follows the farthest seat that gets a mesh: at that distance (Cut) a card is whole and
		// its mesh clear, over the Width before it the card fades out as the mesh fades in. The distance of the
		// n-th nearest seat changes smoothly as the camera moves, so a seat joins or leaves the meshes only
		// where its mesh is invisible (film1 frame 4231: a fixed fade with a capped set made them pop).
		Cut = NearReach - 50.0f;
		// -ColosseumNearMax=<n>: another cap on the meshes (to measure)
		static const bool bNearMaxSet = []() { int32 V = 0; if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumNearMax="), V)) { CVarNearMax->Set(V); } return true; }();
		(void)bNearMaxSet;
		const int32 NearMax = FMath::Max(CVarNearMax.GetValueOnGameThread(), 1);
		if (bLog)
		{
			UE_LOG(LogTemp, Display, TEXT("ColosseumCrowd near: %d seats within %.0f cm, cut %.0f cm"), Found.Num(), NearReach,
				Found.Num() > NearMax ? FMath::Min(Cut, Found[NearMax].Key) : Cut);
		}
		if (Found.Num() > NearMax)
		{
			Cut = FMath::Min(Cut, Found[NearMax].Key);
			Found.SetNum(NearMax, EAllowShrinking::No);
		}
		// The full look's figures nearly match their cards. Each seat changes from card to mesh at once, at its own
		// distance within the band (the materials test the seat's pivot against NearFade + NearWidth x its own share), so
		// the band is a scatter of single seats changing, not a screen of dots; it is 30 to 60 cm, crossed in a third of a
		// second at a walk. The old look's ghosts differed from their cards and needed a long, dithered one.
		Width = bFull ? FMath::Clamp(Cut * 0.12f, 30.0f, 60.0f) : FMath::Clamp(Cut * 0.6f, 60.0f, 500.0f);
	}
	// for the test modes' readiness (IsNearSettled): the same seats, none changing over, the camera still
	uint32 SeatsHash = static_cast<uint32>(Found.Num());
	for (const TPair<float, int32>& F : Found)
	{
		SeatsHash = HashCombineFast(SeatsHash, static_cast<uint32>(F.Value));
	}
	NearSteadyFrames = (SeatsHash == NearSeatsHash && !bInTransit && FVector::Dist(Camera, NearCamera) < 1.0f) ? NearSteadyFrames + 1 : 0;
	NearSeatsHash = SeatsHash;
	NearCamera = Camera;
	NearFrame = GFrameCounter;
	if (Material)
	{
		Material->SetScalarParameterValue(TEXT("NearFade"), Cut - Width);
		Material->SetScalarParameterValue(TEXT("NearWidth"), Width);
		Material->SetScalarParameterValue(TEXT("CrowdSeatSwap"), bBySize ? 1.0f : 0.0f);
	}
	for (UMaterialInstanceDynamic* M : NearMaterials)
	{
		M->SetScalarParameterValue(TEXT("NearFade"), Cut - Width);
		M->SetScalarParameterValue(TEXT("NearWidth"), Width);
	}
	if (bFull)
	{
		// how large a figure is in the picture: the film's distances (both films have a focal length of 1.18 frame
		// heights) for this view's, so a closer view or a wider lens keeps the same figures
		float Scale = 1.0f;
		if (ViewSize.X > 0.0 && ViewSize.Y > 0.0 && Fov > 1.0f)
		{
			const float Focal = 0.5f * ViewSize.X / FMath::Tan(FMath::DegreesToRadians(0.5f * Fov)) / FMath::Min(ViewSize.X, ViewSize.Y);
			Scale = FMath::Clamp(1.18f / Focal, 0.25f, 4.0f);
		}
		// with the size rule the meshed seats are the ones a kept mesh moves on (MeshFade < 0)
		UpdateKept(Camera, Scale, bBySize ? -1.0f : Cut - Width, DeltaSeconds);
	}
	// A spectator rising to cheer: in the old look the mesh at rest fades into the cheering one as the cards blend.
	// In the full look the mesh at rest rises towards the pose half way up, where the standing one takes over in the
	// same pose and rises on to its own (at cheer 0.5; the two exist together around it). The materials do that from
	// the weight given here (crowd_look.py: RISE_HLSL, SWAP_HLSL).
	const int32 Total = AllSeats.Num();
	int32 BankCount[NearLodBanks] = {0, 0, 0, 0};
	TArray<TPair<int32, float>> Shown;
	TArray<float> Cheers;
	for (const TPair<float, int32>& F : Found)
	{
		const FNearSeat& S = AllSeats[F.Value];
		const float* KeptCheer = bFull ? Kept.Find(F.Value) : nullptr;
		float Cheer = KeptCheer ? *KeptCheer : CheerOf(S.Random, S.Azimuth, S.Lag, S.Class);
		// -ColosseumCrowdCheer=<0-1>: every near figure held at that stage of its rise (stills of the rise; the cards
		// are held by their material's HeldCheer, above)
		static const float HeldCheer = []() { float V = -1.0f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdCheer="), V); return V; }();
		if (HeldCheer >= 0.0f)
		{
			Cheer = HeldCheer;
		}
		int32 Rest = S.Kind, Up = CheeringKind(S.Kind);
		// the level of detail by the face's size on the screen (crowd40: the size rule's banks, BuildNearFull), with a
		// margin before a seat changes level
		int32 Bank = 0;
		if (bFull && NearBase > 0 && NearKinds.Num() >= NearBase * NearLodBanks)
		{
			if (const float* Px = SeatFacePx.Find(F.Value))
			{
				const float LodScale = FMath::Clamp(CVarLodPx.GetValueOnGameThread(), 0.1f, 20.0f);
				const float Bands[NearLodBanks - 1] = {80.0f * LodScale, 35.0f * LodScale, 15.0f * LodScale};   // face px for LOD0-2
				int32 Want = NearLodBanks - 1;
				for (int32 b = 0; b < NearLodBanks - 1; ++b)
				{
					if (*Px >= Bands[b])
					{
						Want = b;
						break;
					}
				}
				int32& Had = SeatBank.FindOrAdd(F.Value, Want);
				const float Up15 = Had > 0 ? Bands[Had - 1] * 1.15f : 1.0e9f;            // to a finer level
				const float Down15 = Had < NearLodBanks - 1 ? Bands[Had] * 0.85f : -1.0f;  // to a coarser one
				if (*Px >= Up15 || *Px < Down15)
				{
					Had = Want;
				}
				Bank = Had * NearBase;
				++BankCount[Had];
			}
		}
		if (bFull)
		{
			Cheer = FMath::RoundToFloat(Cheer * 64.0f) / 64.0f;
			Cheers.Add(Cheer);
			Rest = S.Kind * 2;
			Up = S.Kind * 2 + 1;
		}
		// the full look: both meshes around the swap between them (cheer 0.5, crowd_look.py: SWAP_HLSL)
		if (Cheer < (bFull ? 0.62f : 0.99f))
		{
			const float* Ease = GroomEase.Find(F.Value);
			// with the MetaHuman head shown, a veiled figure's rest mesh with the veil draped onto it
			const int32 RestK = (bFull && bMHHeads && Ease && *Ease >= 1.0f && FigureRestKind.IsValidIndex(S.Kind) && FigureRestKind[S.Kind] >= 0)
				? FigureRestKind[S.Kind] : Rest;
			Shown.Emplace((RestK + Bank) * Total + F.Value, 1.0f - Cheer + (Ease ? *Ease + (bMHHeads ? 2.0f : 0.0f) : 0.0f));
		}
		if (Cheer > (bFull ? 0.38f : 0.01f))
		{
			Shown.Emplace((Up + Bank) * Total + F.Value, Cheer);
		}
	}
	if (bLog && bBySize)
	{
		UE_LOG(LogTemp, Display, TEXT("ColosseumCrowd by size: LOD0 %d, LOD1 %d, LOD2 %d, LOD3 %d"), BankCount[0], BankCount[1], BankCount[2], BankCount[3]);
	}
#if !PLATFORM_WASM
	// Colosseum.CrowdFaces (with -ColosseumCrowdFaceTest): a switch drops every groom and head shown, and they ease in again
	const int32 Mode = CVarCrowdFaces.GetValueOnGameThread();
	// Colosseum.CrowdFig <NN> (with -ColosseumCrowdFaceTest): every near seat given figure NN (stills of one figure's
	// head and veil; -1 each seat its own again)
	const int32 Fig = CVarCrowdFig.GetValueOnGameThread();
	bool bRefaces = false;
	static const bool bFaceTestRun = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdFaceTest"));
	if (bFaceTestRun && Fig != ForcedFig && AllSeats.Num() > 0)
	{
		if (KindOwn.Num() != AllSeats.Num())
		{
			KindOwn.SetNum(AllSeats.Num());
			for (int32 i = 0; i < AllSeats.Num(); ++i)
			{
				KindOwn[i] = AllSeats[i].Kind;
			}
		}
		const int32 Want = FigureNumber.IndexOfByKey(Fig);
		for (int32 i = 0; i < AllSeats.Num(); ++i)
		{
			AllSeats[i].Kind = Want != INDEX_NONE ? Want : KindOwn[i];
		}
		ForcedFig = Fig;
		bRefaces = true;
	}
	if ((Mode >= 0 && Mode != FaceMode) || bRefaces)
	{
		if (Mode >= 0)
		{
			FaceMode = Mode;
		}
		for (auto& G : GroomShown)
		{
			if (G.Value)
			{
				G.Value->DestroyComponent();
			}
		}
		for (auto& H : HeadShown)
		{
			if (H.Value)
			{
				H.Value->DestroyComponent();
			}
		}
		GroomShown.Reset();
		HeadShown.Reset();
		GroomEase.Reset();
		if (Mode >= 0)
		{
			bGrooms = Mode >= 1;
			bMHHeads = Mode == 2;
		}
		for (int32 f = 0; f < FigureGrooms.Num(); ++f)
		{
			FigureGrooms[f] = bMHHeads ? FigureGroomsMH[f] : FigureGroomsPlain[f];
		}
	}
#endif
	if (bGrooms && bFull)
	{
		UpdateGrooms(Found, Cheers, DeltaSeconds);
	}
	Shown.Sort([](const TPair<int32, float>& A, const TPair<int32, float>& B) { return A.Key < B.Key; });
	// Each instance also carries how fast its weight changes (float 6: per second of the crowd's clock, from its change
	// since the frame before). The material's offset takes the weight as that rate times the crowd's clock less its
	// time now (crowd_look.py near_material): nothing in this frame, and in the velocity pass, which draws the previous
	// frame with the previous frame's time, the weight a frame before, so a rise writes its motion and the temporal
	// upscaler does not smear the rising figures (crowd40, the coordinator's zoom-7 stills, 2026-12-23 evening; a
	// PreviousFrameSwitch in the offset drops the whole offset in UE 5.9). A weight that changed last frame and holds
	// is written once more with the rate 0.
	if (Shown == NearShown && NearPrevStale.IsEmpty())
	{
		return;
	}
	// only the components whose figures changed are filled again; one whose seats are the same and only some weights
	// changed (a figure rising or sitting) gets those weights in place (crowd40: with the size rule's hundreds of
	// meshes the refill every frame cost the game thread several ms), which also keeps the instances' last frame
	TArray<bool> Changed, SeatsChanged;
	Changed.Init(false, NearKinds.Num());
	SeatsChanged.Init(false, NearKinds.Num());
	TMap<int32, float> Before;
	for (const TPair<int32, float>& Code : NearShown)
	{
		Before.Add(Code.Key, Code.Value);
	}
	TSet<int32> Now;
	for (const TPair<int32, float>& Code : Shown)
	{
		Now.Add(Code.Key);
		const float* Was = Before.Find(Code.Key);
		if (!Was)
		{
			SeatsChanged[Code.Key / Total] = true;
		}
		if (!Was || *Was != Code.Value || NearPrevStale.Contains(Code.Key))
		{
			Changed[Code.Key / Total] = true;
		}
	}
	for (const TPair<int32, float>& Code : NearShown)
	{
		if (!Now.Contains(Code.Key))
		{
			Changed[Code.Key / Total] = true;
			SeatsChanged[Code.Key / Total] = true;
		}
	}
	NearShown = Shown;
	TSet<int32> Stale;
	TArray<TArray<FTransform>> Places;
	TArray<TArray<float>> Data;
	TArray<int32> Index;
	Places.SetNum(NearKinds.Num());
	Data.SetNum(NearKinds.Num());
	Index.Init(0, NearKinds.Num());
	for (const TPair<int32, float>& Code : Shown)
	{
		const int32 K = Code.Key / Total;
		if (!Changed[K])
		{
			continue;
		}
		const float* Was = Before.Find(Code.Key);
		const float Prev = Was ? *Was : Code.Value;
		// (a plain weight only: above 1 it carries a groom's or a head's ease, which the offset does not move with)
		const float Rate = (Prev != Code.Value && Prev <= 1.0f && Code.Value <= 1.0f) ? (Code.Value - Prev) / ClockStep : 0.0f;
		if (Prev != Code.Value)
		{
			Stale.Add(Code.Key);
		}
		if (!SeatsChanged[K])
		{
			// the same seats in the same order (Shown is sorted): the weight and the one before in place
			const int32 i = Index[K]++;
			if (Prev != Code.Value || NearPrevStale.Contains(Code.Key))
			{
				NearKinds[K]->SetCustomDataValue(i, 2, Code.Value, false);
				NearKinds[K]->SetCustomDataValue(i, 6, Rate, false);
			}
			continue;
		}
		const FNearSeat& S = AllSeats[Code.Key % Total];
		Places[K].Emplace(FRotator(0.0f, S.Yaw, 0.0f), S.Pos, FVector(S.Size, S.bMirror ? -S.Size : S.Size, S.Size));
		Data[K].Append({S.Random, static_cast<float>(bFull ? S.Class : S.Kind), Code.Value, S.Size, FMath::DegreesToRadians(S.Yaw), S.Drop, Rate});
	}
	NearPrevStale = MoveTemp(Stale);
	for (int32 K = 0; K < NearKinds.Num(); ++K)
	{
		if (!Changed[K])
		{
			continue;
		}
		UInstancedStaticMeshComponent* C = NearKinds[K];
		if (!SeatsChanged[K])
		{
			C->MarkRenderStateDirty();
			continue;
		}
		C->ClearInstances();
		if (Places[K].IsEmpty())
		{
			continue;
		}
		C->AddInstances(Places[K], false, true);
		for (int32 i = 0; i < Places[K].Num(); ++i)
		{
			C->SetCustomData(i, MakeArrayView(&Data[K][i * NearFloats], NearFloats), false);
		}
		C->MarkRenderStateDirty();
	}
}

void AColosseumCrowd::PickBySize(const FVector& Camera, const FRotator& View, float Fov, const FVector2D& ViewSize, float DeltaSeconds,
	TArray<TPair<float, int32>>& Found)
{
	// crowd40 (the user, 2026-12-23: detail by on-screen size; the cards read as flat surfaces): each seat's face height
	// on the screen from its distance, the field of view and the picture's width. In view (or within Around of the
	// camera, so that turning round finds meshes), from MeshPx up every seat is wanted first, then the rest down to
	// MinPx, the largest and those nearest the middle of the frame first, up to the budget. A seat once on its way in
	// keeps its place more easily (a fifth smaller, a little further out of the frame, a quarter more priority), so
	// zooming and turning do not make the edge flicker.
	const FRotationMatrix Axes(View);
	const FVector Fwd = Axes.GetUnitAxis(EAxis::X), Right = Axes.GetUnitAxis(EAxis::Y), Up = Axes.GetUnitAxis(EAxis::Z);
	const float W = ViewSize.X > 0.0 ? static_cast<float>(ViewSize.X) : 1920.0f;
	const float H = ViewSize.Y > 0.0 ? static_cast<float>(ViewSize.Y) : 1080.0f;
	const float FovTanX = FMath::Tan(FMath::DegreesToRadians(0.5f * FMath::Clamp(Fov, 1.0f, 170.0f)));
	const float TanX = PickTanX > 0.0f ? PickTanX : FovTanX;
	const float TanY = PickTanY > 0.0f ? PickTanY : TanX * H / W;
	const float Focal = 0.5f * W / TanX;                  // px at 1 cm per cm of distance
	const float MeshPx = FMath::Max(CVarMeshPx.GetValueOnGameThread(), 1.0f);
	const float MinPx = FMath::Clamp(CVarMeshPxMin.GetValueOnGameThread(), 1.0f, MeshPx);
	static const bool bNearMaxSet = []() { int32 V = 0; if (FParse::Value(FCommandLine::Get(), TEXT("ColosseumNearMax="), V)) { CVarNearMax->Set(V); } return true; }();
	(void)bNearMaxSet;
	const int32 Budget = FMath::Max(CVarNearMax.GetValueOnGameThread(), 1);
	constexpr float Face = 23.0f;                         // cm, chin to crown, of a figure of size 1
	// cm over the seat's pivot (on the step below the seat, at the feet): the seated head, and the figure from its
	// feet and knees to a standing head. 60 cm (before 2026-12-23 evening) was the knees: the front row at the foot of a
	// zoomed frame counted as below it and stayed cards (the coordinator saw them smeared, after_mid_zoom7).
	constexpr float HeadUp = 118.0f;
	constexpr float Spans[4] = {15.0f, 50.0f, 118.0f, 175.0f};
	constexpr float Around = 400.0f;                      // cm: seats out of view this near still count
	// a face smaller than MinPx, or than 0.8 of it for a seat on its way in, is not wanted: most of the seats go by
	// their squared distance alone (a hair more than the limit, the exact test follows)
	const float PxLimit = 0.8f * MinPx;
	const double Reach = 1.001 * Face * Focal / PxLimit;
	const bool bReject = Reach > 20.0;                    // (D is never under 10 below)
	auto PxAt = [&](const FNearSeat& S, float D) { return Face * S.Size * Focal / D; };
	RankedSeats.Reset();
	for (int32 i = 0; i < AllSeats.Num(); ++i)
	{
		const FNearSeat& S = AllSeats[i];
		if (S.Share >= Quality)
		{
			continue;
		}
		const FVector To = S.Pos + FVector(0.0, 0.0, HeadUp * S.Size) - Camera;
		if (bReject && S.Size > 0.5f && To.SizeSquared() > FMath::Square(Reach * S.Size))
		{
			continue;
		}
		const float D = FMath::Max(static_cast<float>(To.Size()), 10.0f);
		const float Px = PxAt(S, D);
		const bool bWas = SwapStep.Contains(i);
		const float Keep = bWas ? 0.8f : 1.0f;
		if (Px < MinPx * Keep)
		{
			continue;
		}
		const float X = static_cast<float>(To | Fwd);
		float Edge = 9.0f;                                // how far out in the frame: 0 the middle, 1 its edge
		if (X > 1.0f)
		{
			// across: the head; up and down: the nearest of the knees, the seated head and a standing head, so a
			// figure whose head is just out of the frame but whose body or raised arms are in it counts as in view
			float EdgeY = 9.0f;
			for (const float Z : Spans)
			{
				EdgeY = FMath::Min(EdgeY, FMath::Abs(static_cast<float>(To | Up) + (Z - HeadUp) * S.Size * static_cast<float>(Up.Z)) / (X * TanY));
			}
			Edge = FMath::Max(FMath::Abs(static_cast<float>(To | Right)) / (X * TanX), EdgeY);
		}
		const bool bInView = Edge <= (bWas ? 1.15f : 1.03f);
		if (!bInView && D > Around)
		{
			continue;
		}
		const float Middle = 1.0f / (1.0f + 0.5f * FMath::Square(FMath::Min(Edge, 1.5f)));
		const float Priority = Px * Middle * (bWas ? 1.25f : 1.0f) + (Px >= MeshPx * Keep ? 1.0e4f : 0.0f);
		RankedSeats.Emplace(-Priority, i);
	}
	RankedSeats.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	if (RankedSeats.Num() > Budget)
	{
		RankedSeats.SetNum(Budget, EAllowShrinking::No);
	}
	WantedSeats.Reset();
	SeatPriority.Reset();
	SeatFacePx.Reset();
	for (const TPair<float, int32>& R : RankedSeats)
	{
		WantedSeats.Add(R.Value);
		SeatPriority.Add(R.Value, -R.Key);
		const FNearSeat& S = AllSeats[R.Value];
		SeatFacePx.Add(R.Value, PxAt(S, FMath::Max(static_cast<float>((S.Pos + FVector(0.0, 0.0, HeadUp * S.Size) - Camera).Size()), 10.0f)));
	}
	// the hand-over: a wanted card comes back to its seat in eight steps, then its mesh takes over; one no longer
	// wanted gives its mesh up at once and its card goes out again
	const float SwapTime = FMath::Max(CVarSwapTime.GetValueOnGameThread(), 0.0f);
	const float Step = SwapTime > 0.0f ? 8.0f * DeltaSeconds / SwapTime : 8.0f;
	for (int32 Seat : WantedSeats)
	{
		float& St = SwapStep.FindOrAdd(Seat, 0.0f);
		St = FMath::Min(St + Step, 8.0f);
	}
	for (auto It = SwapStep.CreateIterator(); It; ++It)
	{
		if (!WantedSeats.Contains(It.Key()))
		{
			It.Value() = FMath::Min(It.Value(), 7.999f) - Step;
			if (It.Value() <= 0.0f)
			{
				It.RemoveCurrent();
			}
		}
	}
	for (auto It = SeatBank.CreateIterator(); It; ++It)
	{
		if (!SwapStep.Contains(It.Key()))
		{
			It.RemoveCurrent();
		}
	}
	for (const TPair<int32, float>& St : SwapStep)
	{
		if (St.Value >= 8.0f)
		{
			Found.Emplace(static_cast<float>(FVector::Dist(Camera, AllSeats[St.Key].Pos)), St.Key);
		}
	}
	Found.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	if (CVarProbe.GetValueOnGameThread() != 0)
	{
		CVarProbe->Set(0, ECVF_SetByConsole);
		UE_LOG(LogTemp, Display, TEXT("ColosseumCrowd probe: view %.0f x %.0f, fov %.2f (tan %.4f), picture tan %.4f x %.4f"), W, H, Fov, FovTanX, TanX, TanY);
		for (int32 i = 0; i < AllSeats.Num(); ++i)
		{
			const FNearSeat& S = AllSeats[i];
			const FVector To = S.Pos + FVector(0.0, 0.0, HeadUp * S.Size) - Camera;
			const float X = static_cast<float>(To | Fwd);
			if (X < 1.0f)
			{
				continue;
			}
			const float Sx = 0.5f * W * (1.0f + static_cast<float>(To | Right) / (X * TanX));
			const float Sy = 0.5f * H * (1.0f - static_cast<float>(To | Up) / (X * TanY));
			if (Sx < -100.0f || Sx > W + 100.0f || Sy < -100.0f || Sy > H + 200.0f)
			{
				continue;
			}
			UE_LOG(LogTemp, Display, TEXT("ColosseumCrowd probe: seat %d at %.0f %.0f px %.0f share %d/%d wanted %d step %.2f kind %d group %d inst %d dist %.0f"),
				i, Sx, Sy, S.Share < Quality ? PxAt(S, FMath::Max(static_cast<float>(To.Size()), 10.0f)) : 0.0f, S.Share, Quality, WantedSeats.Contains(i) ? 1 : 0, SwapStep.FindRef(i), S.Kind, S.Group, S.Instance, To.Size());
		}
	}
	static const bool bLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdLog"));
	if (bLog)
	{
		UE_LOG(LogTemp, Display, TEXT("ColosseumCrowd by size: fov %.1f, %d wanted (budget %d), %d meshed, %d changing over, farthest meshed %.0f cm"),
			Fov, WantedSeats.Num(), Budget, Found.Num(), SwapStep.Num() - Found.Num(), Found.Num() ? Found.Last().Key : 0.0f);
	}
}

void AColosseumCrowd::UpdateGrooms(const TArray<TPair<float, int32>>& Found, const TArray<float>& Cheers, float DeltaSeconds)
{
	// the figures at rest that have a groom, within reach (Colosseum.CrowdGroomReach), the nearest in view first: a seat
	// outside the view counts four times as far (crowd40: from the arena floor the podium's front rows in view get them,
	// not the seats beside or behind the camera)
	const float GroomReachNow = FMath::Clamp(CVarGroomReach.GetValueOnGameThread(), 0.0f, 30.0f) * 100.0f;
	const int32 GroomMax = FMath::Clamp(CVarGroomMax.GetValueOnGameThread(), 0, 64);
	FVector Eye = FVector::ZeroVector, Ahead = FVector::ForwardVector;
	float CosHalf = 0.5f;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		if (PC->PlayerCameraManager)
		{
			Eye = PC->PlayerCameraManager->GetCameraLocation();
			Ahead = PC->PlayerCameraManager->GetCameraRotation().Vector();
			// the cone round the frame's corners (16:9)
			const float H = FMath::Tan(FMath::DegreesToRadians(0.5f * PC->PlayerCameraManager->GetFOVAngle()));
			CosHalf = FMath::Cos(FMath::Atan(H * FMath::Sqrt(1.0f + 0.3164f)));
		}
	}
	TArray<TPair<float, int32>> Ranked;
	const bool bBySize = CVarBySize.GetValueOnGameThread() != 0 && SeatFacePx.Num() > 0;
	const float GroomPx = FMath::Max(CVarGroomPx.GetValueOnGameThread(), 1.0f);
	for (int32 i = 0; bBySize && i < Found.Num(); ++i)
	{
		// by size (crowd40): the meshed seats at rest whose faces are at least GroomPx high (a fifth less to keep one),
		// the most wanted first (PickBySize's priority: the largest, nearest the middle of the frame)
		const int32 Seat = Found[i].Value;
		const FNearSeat& S = AllSeats[Seat];
		const bool bHas = GroomShown.Contains(Seat) || GroomEase.Contains(Seat);
		if (SeatFacePx.FindRef(Seat) >= GroomPx * (bHas ? 0.8f : 1.0f) && Cheers.IsValidIndex(i) && Cheers[i] <= 0.0f
			&& FigureGrooms.IsValidIndex(S.Kind) && FigureGrooms[S.Kind] && (!bMHHeads || FigureHeads[S.Kind]))
		{
			Ranked.Emplace(-SeatPriority.FindRef(Seat) * (bHas ? 1.25f : 1.0f), Seat);
		}
	}
	for (int32 i = 0; !bBySize && i < Found.Num(); ++i)
	{
		const FNearSeat& S = AllSeats[Found[i].Value];
		if (Found[i].Key < GroomReachNow && Cheers.IsValidIndex(i) && Cheers[i] <= 0.0f && FigureGrooms.IsValidIndex(S.Kind) && FigureGrooms[S.Kind]
			&& (!bMHHeads || FigureHeads[S.Kind]))
		{
			const FVector To = (S.Pos + FVector(0.0, 0.0, 40.0 * S.Size) - Eye).GetSafeNormal();
			const bool bInView = FVector::DotProduct(To, Ahead) > CosHalf;
			Ranked.Emplace(Found[i].Key * (bInView ? 1.0f : 4.0f) * (GroomShown.Contains(Found[i].Value) ? 0.9f : 1.0f), Found[i].Value);
		}
	}
	Ranked.Sort([](const TPair<float, int32>& A, const TPair<float, int32>& B) { return A.Key < B.Key; });
	TSet<int32> Wanted;
	for (int32 i = 0; i < Ranked.Num() && Wanted.Num() < GroomMax; ++i)
	{
		Wanted.Add(Ranked[i].Value);
	}
	const float Step = DeltaSeconds / GroomEaseTime;
	for (int32 Seat : Wanted)
	{
		float& E = GroomEase.FindOrAdd(Seat, 0.0f);
		E = FMath::Min(E + Step, 1.0f);
	}
	for (auto It = GroomEase.CreateIterator(); It; ++It)
	{
		if (!Wanted.Contains(It.Key()))
		{
			It.Value() -= Step;
			if (It.Value() <= 0.0f)
			{
				It.RemoveCurrent();
			}
		}
	}
	// a groom shows once its figure is still (ease 1, where the material drops the texture's beard and brows)
	for (auto It = GroomShown.CreateIterator(); It; ++It)
	{
		const float* E = GroomEase.Find(It.Key());
		if (!Wanted.Contains(It.Key()) || !E || *E < 1.0f)
		{
			if (It.Value())
			{
				It.Value()->DestroyComponent();
			}
			TObjectPtr<UStaticMeshComponent> HeadComp;
			if (HeadShown.RemoveAndCopyValue(It.Key(), HeadComp) && HeadComp)
			{
				HeadComp->DestroyComponent();
			}
			It.RemoveCurrent();
		}
	}
	for (int32 Seat : Wanted)
	{
		if (GroomEase.FindRef(Seat) < 1.0f || GroomShown.Contains(Seat))
		{
			continue;
		}
		const FNearSeat& S = AllSeats[Seat];
		UGroomComponent* G = NewObject<UGroomComponent>(this);
		G->SetupAttachment(GetRootComponent());
		G->SetMobility(EComponentMobility::Movable);
		G->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		G->SetWorldTransform(FTransform(FRotator(0.0f, S.Yaw, 0.0f), S.Pos, FVector(S.Size, S.bMirror ? -S.Size : S.Size, S.Size)));
		G->SetGroomAsset(FigureGrooms[S.Kind]);
		GroomColour(G, S.Random);
		G->SetVisibility(bShown);
		G->RegisterComponent();
		GroomShown.Add(Seat, G);
		if (bMHHeads && FigureHeads[S.Kind])
		{
			UStaticMeshComponent* H = NewObject<UStaticMeshComponent>(this);
			H->SetupAttachment(GetRootComponent());
			H->SetMobility(EComponentMobility::Movable);
			H->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			H->SetStaticMesh(FigureHeads[S.Kind]);
			H->SetWorldTransform(G->GetComponentTransform());
			H->SetVisibility(bShown);
			H->RegisterComponent();
			HeadShown.Add(Seat, H);
		}
	}
}

// The groom's colour is the seat's own hair tone (crowd_look.py near_material: hairTone, by h5 = frac(Rnd * 71.9 +
// 0.31); the same bands as MetaHuman melanin and redness), so beard, brows and the MetaHuman hair match the hair the
// figure shows from further off; grey as the seat's grey tones, otherwise a little by the figure's age (the groom
// material's own WhiteAmount: ue/scripts/crowd_grooms.py hair_colour)
void AColosseumCrowd::GroomColour(UGroomComponent* G, float Random)
{
	const float H5 = FMath::Frac(Random * 71.9f + 0.31f);
	float Melanin = 0.98f, Redness = 0.15f, Grey = 0.0f;
	if (H5 < 0.26f) { Melanin = 0.98f; Redness = 0.15f; }                  // black
	else if (H5 < 0.56f) { Melanin = 0.93f; Redness = 0.30f; }             // dark brown
	else if (H5 < 0.76f) { Melanin = 0.76f; Redness = 0.35f; }             // brown
	else if (H5 < 0.85f) { Melanin = 0.55f; Redness = 0.40f; }             // light brown
	// (grey: the strands' own melanin light too, or the share of grey strands read as a near-black beard under a grey
	// head of hair, the podium's 1 m zoom, 2026-12-22)
	else if (H5 < 0.93f) { Melanin = 0.45f; Redness = 0.10f; Grey = 0.75f; }   // grey
	else if (H5 < 0.96f) { Melanin = 0.25f; Redness = 0.05f; Grey = 0.95f; }   // light grey
	else { Melanin = 0.70f; Redness = 0.85f; }                             // auburn
	UMaterialInstanceDynamic* M = G->CreateDynamicMaterialInstance(0);
	if (!M)
	{
		return;
	}
	// (MetaHuman's unified hair material, ue/scripts/emperor.py hair_instance)
	float Age = 0.0f;
	M->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Gray Hair Amount")), Age);
	M->SetScalarParameterValue(TEXT("Melanin"), Melanin);
	M->SetScalarParameterValue(TEXT("Redness"), Redness);
	M->SetScalarParameterValue(TEXT("Gray Hair Amount"), FMath::Max(Grey, Age * 0.35f));
}

void AColosseumCrowd::UpdateKept(const FVector& Camera, float Scale, float MeshFade, float DeltaSeconds)
{
	// Close spectators (the user, 2026-12-19: "close up ones need either to stay seated while camera pans, or
	// transition should take at least 2 seconds to look realistic"). A card rises in five pictures (POSE_HLSL); slowed
	// down its steps would show. So, by the film's distances (Scale: see UpdateNear):
	//   - within HoldIn a seat is kept: it starts from whatever it shows when it comes that close;
	//   - kept, a near mesh (clear of the hand-over band) rises or sits towards its own rule over 2-3 s (NearRise x
	//     0.8-1.2), eased in and out, and a card holds its pose;
	//   - past HoldOut (3 m further, so the edge does not flicker) a kept card goes on to its own rule in 0.6-1.2 s
	//     and is then let go: the material follows its rule again (CHEER_HLSL), which it then matches.
	// The cards and meshes read the same value, so a kept pose goes on across the hand-over. In the film all this
	// runs on the film's clock and camera, one step a frame, so a render gives the same frames whatever it saves.
	// -ColosseumCrowdHold=<m> (0: off, as before), -ColosseumCrowdNearRise=<s>.
	static const float HoldIn = []() { float V = 20.0f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdHold="), V); return FMath::Max(V, 0.0f) * 100.0f; }();
	static const float NearRise = []() { float V = 2.5f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumCrowdNearRise="), V); return FMath::Max(V, 0.1f); }();
	static const bool bLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumCrowdLog"));
	const float HoldOut = HoldIn + 300.0f;
	if (HoldIn > 0.0f)
	{
		// the seats coming close
		// with the size rule (MeshFade < 0) the meshed seats are kept wherever they are, and the cells round the camera
		// within the hold's reach
		const float NearReach = MeshFade < 0.0f ? 0.0f : NearReachNow();
		if (MeshFade < 0.0f)
		{
			for (const TPair<int32, float>& St : SwapStep)
			{
				if (!Kept.Contains(St.Key))
				{
					const FNearSeat& S = AllSeats[St.Key];
					Kept.Add(St.Key, CheerOf(S.Random, S.Azimuth, S.Lag, S.Class));
				}
			}
		}
		const float Reach = FMath::Max(HoldIn / Scale, NearReach);
		const FIntPoint Here = CellOf(Camera);
		const int32 Span = FMath::CeilToInt(Reach / CellSize);
		for (int32 dx = -Span; dx <= Span; ++dx)
		{
			for (int32 dy = -Span; dy <= Span; ++dy)
			{
				if (const TArray<int32>* Cell = SeatCells.Find(Here + FIntPoint(dx, dy)))
				{
					for (int32 i : *Cell)
					{
						const FNearSeat& S = AllSeats[i];
						if (S.Share >= Quality || Kept.Contains(i))
						{
							continue;
						}
						const float D = FVector::Dist(Camera, S.Pos);
						if (D * Scale < HoldIn || D < NearReach)
						{
							Kept.Add(i, CheerOf(S.Random, S.Azimuth, S.Lag, S.Class));
						}
					}
				}
			}
		}
	}
	// ease: the speed over the rise, slow at either end (normalised: the whole rise takes the seat's time)
	auto Eased = [](float V) { return 1.4461f * (0.3f + 2.8f * V * (1.0f - V)); };
	int32 Moving = 0, Holding = 0, Leaving = 0;
	for (auto It = Kept.CreateIterator(); It; ++It)
	{
		const FNearSeat& S = AllSeats[It.Key()];
		float& V = It.Value();
		const float D = FVector::Dist(Camera, S.Pos);
		const bool bMoves = MeshFade < 0.0f ? SwapStep.FindRef(It.Key()) >= 8.0f : D < MeshFade - 30.0f;
		if (HoldIn > 0.0f && bMoves)
		{
			const float Goal = CheerOf(S.Random, S.Azimuth, S.Lag, S.Class);
			const float Time = NearRise * (0.8f + 0.4f * FMath::Frac(S.Random * 47.9f + 0.29f));
			const float Step = DeltaSeconds / Time * Eased(V);
			V = Goal > V ? FMath::Min(V + Step, Goal) : FMath::Max(V - Step, Goal);
			Moving += V != Goal;
		}
		else if (HoldIn > 0.0f && D * Scale < HoldOut)
		{
			++Holding;
		}
		else if (!SwapStep.Contains(It.Key()))
		{
			const float Goal = CheerOf(S.Random, S.Azimuth, S.Lag, S.Class);
			const float Step = DeltaSeconds / (2.0f * (0.30f + 0.30f * FMath::Frac(S.Random * 59.1f + 0.71f)));
			V = Goal > V ? FMath::Min(V + Step, Goal) : FMath::Max(V - Step, Goal);
			++Leaving;
			if (FMath::Abs(V - Goal) < 0.002f)
			{
				It.RemoveCurrent();
			}
		}
	}
	// to the cards: only the groups with a seat changed are sent again
	// Each card also carries how fast its kept cheer changes (float 9, per second of the crowd's clock), which its
	// offset runs on as the near figures' weight does (UpdateNear), so a kept rise writes its motion; a code that changed
	// last frame and holds is written once more with the rate 0 (crowd40)
	TSet<int32> Dirty;
	TMap<int32, float> PrevNow;
	auto Send = [&](int32 Seat, float Code)
	{
		const FNearSeat& S = AllSeats[Seat];
		if (Groups.IsValidIndex(S.Group))
		{
			const float* Sent = KeptSent.Find(Seat);
			const float Prev = Sent ? *Sent : 0.0f;     // what float 8 held until now (0 from the start)
			// the kept cheer + 1 in each (the code less 4 x its hand-over step), 0 where none is kept
			auto KeptPart = [](float C) { return C - 4.0f * FMath::FloorToFloat(C / 4.0f + 1.0e-3f); };
			const float KA = KeptPart(Prev), KB = KeptPart(Code);
			const float Rate = (KA > 0.5f && KB > 0.5f) ? (KB - KA) / ClockStep : 0.0f;
			Groups[S.Group]->SetCustomDataValue(S.Instance, KeptFloat, Code, false);
			Groups[S.Group]->SetCustomDataValue(S.Instance, KeptFloat + 1, Rate, false);
			Dirty.Add(S.Group);
			if (Prev != Code)
			{
				PrevNow.Add(Seat, Code);
			}
		}
	};
	// the code: 4 x the hand-over's step (the size rule, crowd_look.py seat_hlsl: 0 a card, 1-7 its plane coming back to
	// the seat, 8 its mesh shown) + the kept cheer + 1 (0: its own rule)
	auto CodeOf = [&](int32 Seat)
	{
		float Code = 0.0f;
		if (const float* K = Kept.Find(Seat))
		{
			Code = 1.0f + FMath::RoundToFloat(*K * 256.0f) / 256.0f;
		}
		if (const float* St = SwapStep.Find(Seat))
		{
			Code += 4.0f * FMath::FloorToFloat(FMath::Clamp(*St, 0.0f, 8.0f));
		}
		return Code;
	};
	auto SendIfChanged = [&](int32 Seat)
	{
		const float Code = CodeOf(Seat);
		const float* Sent = KeptSent.Find(Seat);
		if (!Sent || *Sent != Code)
		{
			Send(Seat, Code);
			KeptSent.Add(Seat, Code);
		}
	};
	for (const TPair<int32, float>& K : Kept)
	{
		SendIfChanged(K.Key);
	}
	for (const TPair<int32, float>& St : SwapStep)
	{
		if (!Kept.Contains(St.Key))
		{
			SendIfChanged(St.Key);
		}
	}
	for (auto It = KeptSent.CreateIterator(); It; ++It)
	{
		if (!Kept.Contains(It.Key()) && !SwapStep.Contains(It.Key()))
		{
			Send(It.Key(), 0.0f);
			It.RemoveCurrent();
		}
	}
	// the ones that changed last frame and not again: their previous code catches up
	for (const TPair<int32, float>& P : CardPrevStale)
	{
		if (!PrevNow.Contains(P.Key))
		{
			const FNearSeat& S = AllSeats[P.Key];
			if (Groups.IsValidIndex(S.Group))
			{
				Groups[S.Group]->SetCustomDataValue(S.Instance, KeptFloat + 1, 0.0f, false);
				Dirty.Add(S.Group);
			}
		}
	}
	CardPrevStale = MoveTemp(PrevNow);
	for (int32 g : Dirty)
	{
		Groups[g]->MarkRenderStateDirty();
	}
	if (bLog)
	{
		UE_LOG(LogTemp, Display, TEXT("ColosseumCrowd kept: %d (moving %d, holding %d, leaving %d), scale %.2f, %d groups sent"),
			Kept.Num(), Moving, Holding, Leaving, Scale, Dirty.Num());
	}
}

bool AColosseumCrowd::IsNearSettled(FString* Why) const
{
	// near figures are placed in UpdateNear (each frame while the crowd is shown); not shown, or not updated in the
	// last frames (hidden): nothing to wait for
	constexpr int32 SteadyFrames = 10;
	if (!bShown || NearKinds.Num() == 0 || GFrameCounter > NearFrame + 2)
	{
		return true;
	}
	if (NearSteadyFrames >= SteadyFrames)
	{
		return true;
	}
	if (Why)
	{
		*Why = FString::Printf(TEXT("near crowd steady %d of %d frames"), NearSteadyFrames, SteadyFrames);
	}
	return false;
}
