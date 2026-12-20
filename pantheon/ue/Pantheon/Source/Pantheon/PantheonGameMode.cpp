#include "PantheonGameMode.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Monuments.h"
#include "MonumentsHUD.h"
#include "MonumentsInvaders.h"
#include "PantheonVisitor.h"

namespace
{
	/** The seven tile mosaics (blender/build_pantheon.py build_invaders; put into the level by ue/scripts/place_invaders.py
	 * as /Game/Architecture/Invader_*). Where each is, measured from its FBX (centre of its tiles' faces, the way they
	 * face, their up), Blender metres; where to stand to find it (feet; the floor is at 0, the forecourt at -1.42, the
	 * colonnade at -0.82; tried with -PantheonInvaderTour), and how near one must be. */
	struct FPlace
	{
		const TCHAR* Name;
		FVector Position, Normal, Up, From;
		float Radius;   // metres
		bool bFly;
		const TCHAR* Hint;
	};
	const FPlace Places[] = {
		{TEXT("Dome"), {-20.985, 2.364, 29.185}, {0.936, -0.106, -0.335}, {0.33, -0.04, 0.94}, {-3.0, 0.3, 0.0}, 36.0f, false,
			TEXT("in a coffer of the lowest ring that has lost its rosette")},
		{TEXT("Altar"), {4.133, 18.958, 0.598}, {0.981, -0.195, 0.0}, {0.0, 0.0, 1.0}, {6.5, 17.0, 0.0}, 5.0f, false,
			TEXT("on the side of the altar by the door, away from the doorway")},
		{TEXT("Exedra"), {17.790, 18.214, 1.761}, {-0.707, -0.707, 0.0}, {0.0, 0.0, 1.0}, {17.89, 12.52, 0.0}, 8.0f, false,
			TEXT("on the back wall of an exedra, behind its statue, seen past a column")},
		{TEXT("Jupiter"), {-1.520, -22.120, 1.011}, {-1.0, 0.0, 0.0}, {0.0, 0.0, 1.0}, {-4.0, -20.6, 0.0}, 5.0f, false,
			TEXT("on the side of Jupiter's pedestal")},
		{TEXT("Drum"), {13.116, -24.668, 0.580}, {0.469, -0.883, 0.0}, {0.0, 0.0, 1.0}, {14.29, -26.88, -1.42}, 5.0f, false,
			TEXT("outside, on the drum behind the rotunda")},
		{TEXT("Colonnade"), {-32.300, 118.584, 0.899}, {0.0, -1.0, 0.0}, {0.0, 0.0, 1.0}, {-32.3, 116.9, -0.82}, 5.0f, false,
			TEXT("in a shop doorway of the west colonnade")},
		{TEXT("Basilica"), {0.001, -34.022, 23.449}, {0.0, 0.405, 0.914}, {0.0, -0.91, 0.41}, {0.0, -37.0, 35.4}, 15.0f, true,
			TEXT("on the roof of the basilica behind, seen flying")},
	};

	TArray<FMonumentsInvader> MakeInvaders()
	{
		auto Dir = [](const FVector& B) { return FVector(B.X, -B.Y, B.Z).GetSafeNormal(); };
		TArray<FMonumentsInvader> Out;
		for (const FPlace& P : Places)
		{
			FMonumentsInvader I;
			I.Name = I.Design = P.Name;
			I.Hint = P.Hint;
			I.LevelMesh = FString(TEXT("/Game/Architecture/Invader_")) + P.Name;
			I.Position = Monuments::FromBlender(P.Position);
			I.Normal = Dir(P.Normal);
			I.Up = Dir(P.Up);
			I.From = Monuments::FromBlender(P.From);
			I.Radius = P.Radius * 100.0f;
			I.bFly = P.bFly;
			Out.Add(I);
		}
		return Out;
	}
}

APantheonGameMode::APantheonGameMode()
{
	DefaultPawnClass = APantheonVisitor::StaticClass();
	HUDClass = AMonumentsHUD::StaticClass();
}

void APantheonGameMode::RestartPlayer(AController* NewPlayer)
{
	// the level has no PlayerStart; the visitor starts in the forecourt facing the portico
	RestartPlayerAtTransform(NewPlayer, APantheonVisitor::StartTransform());
}

void APantheonGameMode::BeginPlay()
{
	Super::BeginPlay();
	// Flame and smoke cards are engine planes with simple box collision: the visitor would bump into
	// invisible walls at every brazier, so they stop colliding (the braziers themselves still do).
	int32 Cards = 0;
	for (TActorIterator<AStaticMeshActor> It(GetWorld()); It; ++It)
	{
		UStaticMeshComponent* Mesh = It->GetStaticMeshComponent();
		if (Mesh && Mesh->GetStaticMesh() && Mesh->GetStaticMesh()->GetPathName().StartsWith(TEXT("/Engine/BasicShapes/Plane")))
		{
			Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			++Cards;
		}
	}
	UE_LOG(LogTemp, Log, TEXT("Pantheon: collision off on %d flame and smoke cards"), Cards);

	// The sun's shadows are ray traced in the walk-through. With virtual shadow maps its shadow edge
	// on the portico shafts came out as a coarse sawtooth whatever the resolution, page pool or bias;
	// cascaded shadow maps were clean but halved the frame rate (every fire light then renders cube
	// shadow maps of the Nanite statues). Only the sun changes: the fires keep virtual shadow maps,
	// and the films (Movie Render Queue, own game mode) are unaffected (user, 2026-11-23).
	for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
	{
		if (UDirectionalLightComponent* Sun = Cast<UDirectionalLightComponent>(It->GetLightComponent()))
		{
			Sun->CastRaytracedShadow = ECastRayTracedShadow::Enabled;
			Sun->MarkRenderStateDirty();
		}
	}

	// The hidden mosaics: counted when found, with a chime, and the finds saved. The test modes and the films
	// neither find nor save (the invader tour does its own finding, without saving).
	Invaders = GetWorld()->SpawnActor<AMonumentsInvaders>();
	Invaders->SlotName = TEXT("PantheonInvaders");
	FString Unused;
	const TCHAR* Cmd = FCommandLine::Get();
	if (FParse::Param(Cmd, TEXT("PantheonTour")) || FParse::Value(Cmd, TEXT("PantheonShots="), Unused) || FParse::Value(Cmd, TEXT("PantheonFilm="), Unused)
		|| FParse::Value(Cmd, TEXT("PantheonLeakTest="), Unused))
	{
		Invaders->bPersist = false;
		Invaders->bFinding = false;
	}
	Invaders->Place(MakeInvaders());

	// the status line as before: place, walking or flying, zoom, exposure, quality
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (AMonumentsHUD* Hud = PC ? Cast<AMonumentsHUD>(PC->MyHUD) : nullptr)
	{
		TWeakObjectPtr<APlayerController> WeakPC(PC);
		Hud->StatusLine = [WeakPC]()
		{
			const APantheonVisitor* V = WeakPC.IsValid() ? Cast<APantheonVisitor>(WeakPC->GetPawn()) : nullptr;
			if (!V)
			{
				return FString();
			}
			static const TCHAR* const Quality[] = {TEXT("smooth"), TEXT("balanced"), TEXT("detailed")};
			return FString::Printf(TEXT("%s   |   %s   |   zoom %.1fx   |   exposure %+.1f EV%s   |   quality %s   |   H help"),
				*V->GetViewpointName(), V->IsFlying() ? TEXT("flying") : TEXT("walking"), V->GetZoom(), V->GetExposure(),
				V->GetExposureOffset() != 0.0f ? *FString::Printf(TEXT(" (%+.1f)"), V->GetExposureOffset()) : TEXT(""),
				Quality[FMath::Clamp(V->GetQualityLevel(), 1, 3) - 1]);
		};
	}
}
