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
