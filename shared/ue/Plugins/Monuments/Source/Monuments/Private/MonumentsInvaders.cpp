#include "MonumentsInvaders.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/AudioComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Dom/JsonObject.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "UObject/UObjectIterator.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/FileHelper.h"
#include "Monuments.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Sound/SoundWaveProcedural.h"
#include "TimerManager.h"

namespace
{
	FVector ReadVector(const TSharedPtr<FJsonObject>& O, const TCHAR* Field, const FVector& Default)
	{
		const TArray<TSharedPtr<FJsonValue>>* A = nullptr;
		if (!O->TryGetArrayField(Field, A) || A->Num() != 3)
		{
			return Default;
		}
		return FVector((*A)[0]->AsNumber(), (*A)[1]->AsNumber(), (*A)[2]->AsNumber());
	}
}

AMonumentsInvaders::AMonumentsInvaders()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 0.1f;   // ten looks a second are plenty
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

bool AMonumentsInvaders::Load(const FString& JsonFile)
{
	FString Text;
	TSharedPtr<FJsonObject> Root;
	if (!FFileHelper::LoadFileToString(Text, *JsonFile) || !FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Root) || !Root)
	{
		UE_LOG(LogMonuments, Error, TEXT("invaders: cannot read %s"), *JsonFile);
		return false;
	}
	Root->TryGetStringField(TEXT("mesh_path"), MeshPath);
	Root->TryGetStringField(TEXT("slot"), SlotName);
	double Radius = FindRadius / 100.0;
	if (Root->TryGetNumberField(TEXT("radius"), Radius))
	{
		FindRadius = Radius * 100.0;
	}
	const TArray<TSharedPtr<FJsonValue>>* List = nullptr;
	if (!Root->TryGetArrayField(TEXT("invaders"), List))
	{
		UE_LOG(LogMonuments, Error, TEXT("invaders: %s has no list"), *JsonFile);
		return false;
	}
	TArray<FMonumentsInvader> Read;
	for (const TSharedPtr<FJsonValue>& V : *List)
	{
		const TSharedPtr<FJsonObject> O = V->AsObject();
		if (!O)
		{
			continue;
		}
		FMonumentsInvader I;
		O->TryGetStringField(TEXT("name"), I.Name);
		O->TryGetStringField(TEXT("design"), I.Design);
		O->TryGetStringField(TEXT("hint"), I.Hint);
		O->TryGetStringField(TEXT("level_mesh"), I.LevelMesh);
		O->TryGetBoolField(TEXT("fly"), I.bFly);
		double OwnRadius = 0.0;
		if (O->TryGetNumberField(TEXT("radius"), OwnRadius))
		{
			I.Radius = OwnRadius * 100.0;
		}
		FString State;
		O->TryGetStringField(TEXT("state"), State);
		I.State = State.IsEmpty() ? NAME_None : FName(*State);
		I.Position = Monuments::FromBlender(ReadVector(O, TEXT("position"), FVector::ZeroVector));
		const FVector N = ReadVector(O, TEXT("normal"), FVector(1.0, 0.0, 0.0));
		I.Normal = FVector(N.X, -N.Y, N.Z).GetSafeNormal();
		const FVector DefaultUp = FMath::Abs(I.Normal.Z) > 0.9 ? FVector(1.0, 0.0, 0.0) : FVector(0.0, 0.0, 1.0);
		const FVector U = ReadVector(O, TEXT("up"), FVector(DefaultUp.X, -DefaultUp.Y, DefaultUp.Z));
		I.Up = FVector(U.X, -U.Y, U.Z).GetSafeNormal();
		I.From = Monuments::FromBlender(ReadVector(O, TEXT("from"), Monuments::ToBlender(I.Position + I.Normal * 200.0)));
		Read.Add(I);
	}
	Place(Read);
	UE_LOG(LogMonuments, Display, TEXT("invaders: read from %s"), *JsonFile);
	return true;
}

void AMonumentsInvaders::Place(const TArray<FMonumentsInvader>& List)
{
	for (FMonumentsInvader I : List)
	{
		if (I.Name.IsEmpty())
		{
			I.Name = I.Design;
		}
		if (!I.LevelMesh.IsEmpty())
		{
			// already in the level: found by its mesh, shown and hidden with the state like a placed one
			for (TObjectIterator<UStaticMeshComponent> It; It; ++It)
			{
				if (It->GetWorld() == GetWorld() && It->GetStaticMesh() && It->GetStaticMesh()->GetPackage()->GetName() == I.LevelMesh)
				{
					I.Mesh = *It;
					break;
				}
			}
			if (!I.Mesh)
			{
				UE_LOG(LogMonuments, Warning, TEXT("invaders: %s is not in this level (%s), left out"), *I.Name, *I.LevelMesh);
				continue;
			}
			Invaders.Add(I);
			continue;
		}
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *(MeshPath + TEXT("SM_Invader_") + I.Design));
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
		C->SetupAttachment(RootComponent);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		C->bAffectDistanceFieldLighting = false;
		C->SetStaticMesh(Mesh);
		C->RegisterComponent();
		// a few millimetres off the surface, so that no part of the grout sinks into the wall
		C->SetWorldLocationAndRotation(I.Position + I.Normal * 0.3, FRotationMatrix::MakeFromXZ(I.Normal, I.Up).Rotator());
		UE_CLOG(!Mesh, LogMonuments, Warning, TEXT("invaders: no mesh for %s (%sSM_Invader_%s)"), *I.Name, *MeshPath, *I.Design);
		Meshes.Add(C);
		I.Mesh = C;
		Invaders.Add(I);
	}
	if (bPersist)
	{
		if (const UMonumentsSaveGame* S = Cast<UMonumentsSaveGame>(UGameplayStatics::LoadGameFromSlot(SlotName, 0)))
		{
			for (FMonumentsInvader& I : Invaders)
			{
				I.bFound = S->Found.Contains(I.Name);
			}
		}
	}
	SetWorldState(WorldState);
	UE_LOG(LogMonuments, Display, TEXT("invaders: %d placed, %d found before"), Invaders.Num(), NumFound());
}

void AMonumentsInvaders::SetWorldState(FName State)
{
	WorldState = State;
	for (FMonumentsInvader& I : Invaders)
	{
		if (I.Mesh)
		{
			I.Mesh->SetVisibility(I.State.IsNone() || I.State == WorldState);
		}
	}
}

int32 AMonumentsInvaders::NumFound() const
{
	int32 N = 0;
	for (const FMonumentsInvader& I : Invaders)
	{
		N += I.bFound ? 1 : 0;
	}
	return N;
}

int32 AMonumentsInvaders::IndexOf(const FString& Name) const
{
	return Invaders.IndexOfByPredicate([&Name](const FMonumentsInvader& I) { return I.Name == Name; });
}

bool AMonumentsInvaders::CanSee(int32 Index, const FVector& Eye, bool bCheckScreen, FString* Why) const
{
	auto No = [Why](const FString& S)
	{
		if (Why)
		{
			*Why = S;
		}
		return false;
	};
	const FMonumentsInvader& I = Invaders[Index];
	if (!I.State.IsNone() && I.State != WorldState)
	{
		return No(TEXT("other state"));
	}
	const FVector ToEye = Eye - I.Position;
	if (FVector::DotProduct(ToEye.GetSafeNormal(), I.Normal) < FacingMin)
	{
		return No(TEXT("turned away"));
	}
	if (bCheckScreen)
	{
		const APlayerController* PC = GetWorld()->GetFirstPlayerController();
		FVector2D Screen;
		int32 W = 0, H = 0;
		if (!PC || !PC->ProjectWorldLocationToScreen(I.Position, Screen, false))
		{
			return No(TEXT("behind the camera"));
		}
		PC->GetViewportSize(W, H);
		if (W <= 0 || H <= 0 || Screen.X < ScreenMargin * W || Screen.X > (1.0f - ScreenMargin) * W || Screen.Y < ScreenMargin * H
			|| Screen.Y > (1.0f - ScreenMargin) * H)
		{
			return No(TEXT("off screen"));
		}
	}
	FCollisionQueryParams Params(TEXT("MonumentsInvaderSight"), true);
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		Params.AddIgnoredActor(PC->GetPawn());
	}
	FHitResult Hit;
	if (GetWorld()->LineTraceSingleByChannel(Hit, Eye, I.Position + I.Normal * 4.0, ECC_Visibility, Params))
	{
		return No(FString::Printf(TEXT("hidden by %s at %.1f m"), Hit.GetActor() ? *Hit.GetActor()->GetName() : TEXT("?"), Hit.Distance / 100.0));
	}
	return true;
}

TArray<int32> AMonumentsInvaders::VisibleFrom(const FVector& Eye, float MaxDistance) const
{
	TArray<int32> Out;
	for (int32 i = 0; i < Invaders.Num(); ++i)
	{
		if (FVector::Dist(Eye, Invaders[i].Position) <= MaxDistance && CanSee(i, Eye, false))
		{
			Out.Add(i);
		}
	}
	return Out;
}

void AMonumentsInvaders::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (!bFinding || !PC || !PC->PlayerCameraManager)
	{
		return;
	}
	const FVector Eye = PC->PlayerCameraManager->GetCameraLocation();
	for (int32 i = 0; i < Invaders.Num(); ++i)
	{
		const FMonumentsInvader& I = Invaders[i];
		if (!I.bFound && FVector::DistSquared(Eye, I.Position) < FMath::Square(I.Radius > 0.0f ? I.Radius : FindRadius) && CanSee(i, Eye, true))
		{
			MarkFound(i);
		}
	}
}

void AMonumentsInvaders::MarkFound(int32 Index)
{
	FMonumentsInvader& I = Invaders[Index];
	I.bFound = true;
	LastFound = I.Name;
	LastFoundTime = GetWorld()->GetRealTimeSeconds();
	const int32 N = NumFound();
	UE_LOG(LogMonuments, Display, TEXT("invaders: found %s, %d of %d"), *I.Name, N, Invaders.Num());
	Save();
	Chime();
	OnFound.Broadcast(Index, N);
}

void AMonumentsInvaders::ResetFound(bool bSave)
{
	for (FMonumentsInvader& I : Invaders)
	{
		I.bFound = false;
	}
	LastFound.Reset();
	LastFoundTime = -1000.0;
	if (bSave)
	{
		const bool bWas = bPersist;
		bPersist = true;
		Save();
		bPersist = bWas;
	}
}

void AMonumentsInvaders::Save() const
{
	if (!bPersist)
	{
		return;
	}
	UMonumentsSaveGame* S = Cast<UMonumentsSaveGame>(UGameplayStatics::CreateSaveGameObject(UMonumentsSaveGame::StaticClass()));
	for (const FMonumentsInvader& I : Invaders)
	{
		if (I.bFound)
		{
			S->Found.Add(I.Name);
		}
	}
	UGameplayStatics::SaveGameToSlot(S, SlotName, 0);
}

void AMonumentsInvaders::Chime()
{
	// two struck notes a fifth apart (E6, B6), a bell's partials dying away: made here, so no sound asset is needed
	constexpr int32 Rate = 48000;
	constexpr float Seconds = 1.4f;
	TArray<int16> Pcm;
	Pcm.SetNumZeroed(FMath::RoundToInt(Rate * Seconds));
	const float Notes[2][2] = {{0.0f, 1318.5f}, {0.13f, 1975.5f}};
	const float Partials[3][3] = {{1.0f, 1.0f, 0.45f}, {2.76f, 0.35f, 0.18f}, {5.40f, 0.15f, 0.08f}};   // ratio, level, decay (s)
	for (int32 s = 0; s < Pcm.Num(); ++s)
	{
		const float T = static_cast<float>(s) / Rate;
		float V = 0.0f;
		for (const auto& Note : Notes)
		{
			const float U = T - Note[0];
			if (U < 0.0f)
			{
				continue;
			}
			const float Attack = FMath::Min(U / 0.004f, 1.0f);
			for (const auto& P : Partials)
			{
				V += Attack * P[1] * FMath::Exp(-U / P[2]) * FMath::Sin(2.0f * PI * Note[1] * P[0] * U);
			}
		}
		Pcm[s] = static_cast<int16>(FMath::Clamp(V * 0.22f, -1.0f, 1.0f) * 32767.0f);
	}
	USoundWaveProcedural* Wave = NewObject<USoundWaveProcedural>(this);
	Wave->SetSampleRate(Rate);
	Wave->NumChannels = 1;
	Wave->Duration = Seconds;
	Wave->bLooping = false;
	Wave->QueueAudio(reinterpret_cast<const uint8*>(Pcm.GetData()), Pcm.Num() * sizeof(int16));
	if (UAudioComponent* C = UGameplayStatics::SpawnSound2D(this, Wave, 0.7f))
	{
		TWeakObjectPtr<UAudioComponent> Weak(C);
		FTimerHandle Handle;
		GetWorldTimerManager().SetTimer(Handle, [Weak]()
		{
			if (Weak.IsValid())
			{
				Weak->Stop();
			}
		}, Seconds + 0.1f, false);
	}
}
