#include "ColosseumCrowd.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

namespace
{
	constexpr int32 Wedges = 20;
	constexpr int32 Tiers = 5;
	constexpr int32 Shares = 3;
	constexpr int32 CustomFloats = 5;   // random, kind, yaw (radians), tier, azimuth (radians)
	constexpr int32 Kinds = 8;
	constexpr float CellSize = 300.0f;
	constexpr float NearReach = 800.0f;

	FIntPoint CellOf(const FVector& P) { return FIntPoint(FMath::FloorToInt(P.X / CellSize), FMath::FloorToInt(P.Y / CellSize)); }

	/** How much a spectator cheers now: the cards' rule (build_scene.crowd_material). */
	float CheerOf(float Random, float Azimuth, float Excitement, float WaveAngle, float WaveStrength)
	{
		const float W = WaveStrength * FMath::Pow(FMath::Max(0.0f, FMath::Cos(Azimuth - WaveAngle)), 10.0f);
		return FMath::Clamp((Excitement * 1.15f + W - FMath::Frac(Random * 31.7f)) * 5.0f, 0.0f, 1.0f);
	}

	int32 CheeringKind(int32 Kind) { return Kind == 6 ? 7 : (Kind == 0 ? 1 : 3); }

	struct FSeat
	{
		float X, Y, Z, Yaw, Tier, Random;
	};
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

void AColosseumCrowd::BeginPlay()
{
	Super::BeginPlay();
	UStaticMesh* Card = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Runtime/CrowdCard.CrowdCard"));
	UMaterialInterface* Base = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_Crowd.M_Crowd"));
	FString File = TEXT("seats.bin");
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumSeats="), File);   // another seat file, for stress tests
	TArray<uint8> Bytes;
	const bool bRead = FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectContentDir() / TEXT("Data") / File));
	if (!Card || !Base || !bRead)
	{
		UE_LOG(LogTemp, Error, TEXT("Colosseum: crowd not built (card %d, material %d, seats %d)"), Card != nullptr, Base != nullptr, bRead);
		return;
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
	const FSeat* Data = reinterpret_cast<const FSeat*>(Bytes.GetData());
	Seats = Bytes.Num() / sizeof(FSeat);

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
		const int32 Kind = KindFor(S.Random, Tier);
		Places[Group].Emplace(FRotator(0.0f, S.Yaw, 0.0f), FVector(S.X, S.Y, S.Z), FVector(Size));
		Custom[Group].Append({S.Random, static_cast<float>(Kind), FMath::DegreesToRadians(S.Yaw), static_cast<float>(Tier), Azimuth});
		SeatCells.FindOrAdd(CellOf(FVector(S.X, S.Y, S.Z))).Add(AllSeats.Num());
		AllSeats.Add({FVector(S.X, S.Y, S.Z), S.Yaw, S.Random, Azimuth, Size, Kind, Share});
	}
	for (int32 g = 0; g < NumGroups; ++g)
	{
		if (Places[g].IsEmpty())
		{
			continue;
		}
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetupAttachment(RootComponent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Card);
		C->SetMaterial(0, Material);
		C->NumCustomDataFloats = CustomFloats;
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
			C->SetCustomData(i, MakeArrayView(&Custom[g][i * CustomFloats], CustomFloats), false);
		}
		C->MarkRenderStateDirty();
		Groups.Add(C);
		GroupShare.Add(g % Shares);
	}
	if (UMaterialInterface* NearBase = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_NearGhost.M_NearGhost")))
	{
		NearMaterial = UMaterialInstanceDynamic::Create(NearBase, this);
	}
	for (int32 k = 0; k < Kinds && NearMaterial; ++k)
	{
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("/Game/Runtime/Ghost%d.Ghost%d"), k, k));
		if (!Mesh)
		{
			UE_LOG(LogTemp, Error, TEXT("Colosseum: near ghost %d missing"), k);
			NearKinds.Reset();
			break;
		}
		UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this);
		C->SetupAttachment(RootComponent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetStaticMesh(Mesh);
		C->SetMaterial(0, NearMaterial);
		C->NumCustomDataFloats = 3;   // random, kind, weight (the seated and the cheering mesh cross-fade)
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDynamicIndirectLighting = false;
		C->bAffectDistanceFieldLighting = false;
		C->bVisibleInRayTracing = false;
		C->bReceivesDecals = false;
		C->RegisterComponent();
		NearKinds.Add(C);
	}
	UE_LOG(LogTemp, Log, TEXT("Colosseum: crowd of %d in %d groups, %d near kinds"), Seats, Groups.Num(), NearKinds.Num());
	ApplyVisibility();
}

void AColosseumCrowd::ApplyVisibility()
{
	for (int32 i = 0; i < Groups.Num(); ++i)
	{
		Groups[i]->SetVisibility(bShown && GroupShare[i] < Quality);
	}
	for (UInstancedStaticMeshComponent* C : NearKinds)
	{
		C->SetVisibility(bShown);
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

int32 AColosseumCrowd::NumShown() const
{
	int32 N = 0;
	for (int32 i = 0; i < Groups.Num(); ++i)
	{
		N += Groups[i]->IsVisible() ? Groups[i]->GetInstanceCount() : 0;
	}
	return N;
}

void AColosseumCrowd::SetMood(float Excitement, float WaveAngle, float WaveStrength)
{
	// -ColosseumExcitement=: hold the crowd at one excitement, for stills of it cheering
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumExcitement="), Excitement);
	MoodExcitement = Excitement;
	MoodWaveAngle = WaveAngle;
	MoodWaveStrength = WaveStrength;
	if (Material)
	{
		Material->SetScalarParameterValue(TEXT("Excitement"), Excitement);
		Material->SetScalarParameterValue(TEXT("WaveAngle"), WaveAngle);
		Material->SetScalarParameterValue(TEXT("WaveStrength"), WaveStrength);
	}
}

void AColosseumCrowd::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bShown && NearKinds.Num() == Kinds)
	{
		UpdateNear();
	}
}

void AColosseumCrowd::UpdateNear()
{
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!PC || !PC->PlayerCameraManager)
	{
		return;
	}
	const FVector Camera = PC->PlayerCameraManager->GetCameraLocation();
	// the nearest seats shown at this quality, within reach
	TArray<TPair<float, int32>> Found;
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
	float Cut = NearReach - 50.0f;
	if (Found.Num() > MaxNear)
	{
		Cut = FMath::Min(Cut, Found[MaxNear].Key);
		Found.SetNum(MaxNear);
	}
	const float Width = FMath::Clamp(Cut * 0.6f, 60.0f, 500.0f);
	for (UMaterialInstanceDynamic* M : {Material.Get(), NearMaterial.Get()})
	{
		if (M)
		{
			M->SetScalarParameterValue(TEXT("NearFade"), Cut - Width);
			M->SetScalarParameterValue(TEXT("NearWidth"), Width);
		}
	}
	// a spectator rising to cheer is the seated mesh fading into the cheering one, as the cards blend two cells
	TArray<TPair<int32, float>> Shown;
	for (const TPair<float, int32>& F : Found)
	{
		const FNearSeat& S = AllSeats[F.Value];
		const float Cheer = CheerOf(S.Random, S.Azimuth, MoodExcitement, MoodWaveAngle, MoodWaveStrength);
		if (Cheer < 0.99f)
		{
			Shown.Emplace(F.Value * Kinds + S.Kind, 1.0f - Cheer);
		}
		if (Cheer > 0.01f)
		{
			Shown.Emplace(F.Value * Kinds + CheeringKind(S.Kind), Cheer);
		}
	}
	Shown.Sort([](const TPair<int32, float>& A, const TPair<int32, float>& B) { return A.Key < B.Key; });
	if (Shown == NearShown)
	{
		return;
	}
	NearShown = Shown;
	TArray<TArray<FTransform>> Places;
	TArray<TArray<float>> Data;
	Places.SetNum(Kinds);
	Data.SetNum(Kinds);
	for (const TPair<int32, float>& Code : Shown)
	{
		const FNearSeat& S = AllSeats[Code.Key / Kinds];
		const int32 K = Code.Key % Kinds;
		Places[K].Emplace(FRotator(0.0f, S.Yaw, 0.0f), S.Pos, FVector(S.Size));
		Data[K].Append({S.Random, static_cast<float>(S.Kind), Code.Value});
	}
	for (int32 K = 0; K < Kinds; ++K)
	{
		UInstancedStaticMeshComponent* C = NearKinds[K];
		C->ClearInstances();
		if (Places[K].IsEmpty())
		{
			continue;
		}
		C->AddInstances(Places[K], false, true);
		for (int32 i = 0; i < Places[K].Num(); ++i)
		{
			C->SetCustomData(i, MakeArrayView(&Data[K][i * 3], 3), false);
		}
		C->MarkRenderStateDirty();
	}
}
