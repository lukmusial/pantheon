#include "ColosseumCrowd.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

namespace
{
	constexpr int32 Wedges = 20;
	constexpr int32 Tiers = 5;

	struct FSeat
	{
		float X, Y, Z, Yaw, Tier, Random;
	};
}

AColosseumCrowd::AColosseumCrowd()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AColosseumCrowd::BeginPlay()
{
	Super::BeginPlay();
	UStaticMesh* Card = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Runtime/CrowdCard.CrowdCard"));
	UMaterialInterface* Material = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_Crowd.M_Crowd"));
	FString File = TEXT("seats.bin");
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumSeats="), File);   // another seat file, for stress tests
	TArray<uint8> Bytes;
	const bool bRead = FFileHelper::LoadFileToArray(Bytes, *(FPaths::ProjectContentDir() / TEXT("Data") / File));
	if (!Card || !Material || !bRead)
	{
		UE_LOG(LogTemp, Error, TEXT("Colosseum: crowd not built (card %d, material %d, seats %d)"), Card != nullptr, Material != nullptr, bRead);
		return;
	}
	const FSeat* Data = reinterpret_cast<const FSeat*>(Bytes.GetData());
	Seats = Bytes.Num() / sizeof(FSeat);

	TArray<TArray<FTransform>> Places;
	TArray<TArray<float>> Custom;
	Places.SetNum(Wedges * Tiers);
	Custom.SetNum(Wedges * Tiers);
	for (int32 i = 0; i < Seats; ++i)
	{
		const FSeat& S = Data[i];
		const float Turn = (FMath::Atan2(S.Y, S.X) + UE_PI) / UE_TWO_PI;
		const int32 Tier = FMath::Clamp(FMath::RoundToInt(S.Tier), 0, Tiers - 1);
		const int32 Group = FMath::Min(FMath::FloorToInt(Turn * Wedges), Wedges - 1) * Tiers + Tier;
		const float Size = 0.92f + 0.16f * FMath::Frac(S.Random * 17.0f);
		Places[Group].Emplace(FRotator(0.0f, S.Yaw, 0.0f), FVector(S.X, S.Y, S.Z), FVector(Size));
		Custom[Group].Append({S.Random, static_cast<float>(Tier), FMath::DegreesToRadians(S.Yaw)});
	}
	for (int32 g = 0; g < Places.Num(); ++g)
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
		C->NumCustomDataFloats = 3;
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
			C->SetCustomData(i, MakeArrayView(&Custom[g][i * 3], 3), false);
		}
		C->MarkRenderStateDirty();
		Groups.Add(C);
	}
	UE_LOG(LogTemp, Log, TEXT("Colosseum: crowd of %d in %d groups"), Seats, Groups.Num());
}

void AColosseumCrowd::SetShown(bool bShown)
{
	for (UInstancedStaticMeshComponent* C : Groups)
	{
		C->SetVisibility(bShown);
	}
}
