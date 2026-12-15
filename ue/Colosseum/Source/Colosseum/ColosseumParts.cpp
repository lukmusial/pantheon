#include "ColosseumParts.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"

AColosseumParts::AColosseumParts()
{
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Static);
}

void AColosseumParts::AddPart(UStaticMesh* Mesh, const TArray<FTransform>& Where, bool bCollide)
{
	UInstancedStaticMeshComponent* C = NewObject<UInstancedStaticMeshComponent>(this, NAME_None, RF_Transactional);
	C->SetMobility(EComponentMobility::Static);
	C->SetupAttachment(RootComponent);
	C->SetStaticMesh(Mesh);
	C->SetCollisionEnabled(bCollide ? ECollisionEnabled::QueryAndPhysics : ECollisionEnabled::NoCollision);
	AddInstanceComponent(C);
	C->RegisterComponent();
	C->AddInstances(Where, false, true);
}

void AColosseumParts::PrepareMesh(UStaticMesh* Mesh, int32 LumenCards)
{
#if WITH_EDITOR
	Mesh->Modify();
	FMeshNaniteSettings Nanite = Mesh->GetNaniteSettings();
	Nanite.bEnabled = false;
	Mesh->SetNaniteSettings(Nanite);
	Mesh->GetSourceModel(0).BuildSettings.MaxLumenMeshCards = LumenCards;
	Mesh->PostEditChange();
#endif
}

void AColosseumParts::SetDetailLevels(UStaticMesh* Mesh, const TArray<FVector2D>& Levels)
{
#if WITH_EDITOR
	Mesh->Modify();
	Mesh->SetNumSourceModels(Levels.Num());
	Mesh->SetAutoComputeLODScreenSize(false);
	const FMeshBuildSettings Build = Mesh->GetSourceModel(0).BuildSettings;
	for (int32 i = 0; i < Levels.Num(); ++i)
	{
		FStaticMeshSourceModel& Model = Mesh->GetSourceModel(i);
		Model.BuildSettings = Build;
		Model.ReductionSettings.PercentTriangles = Levels[i].X;
		Model.ReductionSettings.BaseLODModel = 0;
		Model.ScreenSize.Default = Levels[i].Y;
	}
	for (int32 i = 1; i < Levels.Num(); ++i)
	{
		Mesh->GetSectionInfoMap().Set(i, 0, Mesh->GetSectionInfoMap().Get(0, 0));
	}
	Mesh->PostEditChange();
#endif
}
