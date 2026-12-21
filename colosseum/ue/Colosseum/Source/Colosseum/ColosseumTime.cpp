#include "ColosseumTime.h"
#include "ColosseumWebCollision.h"

#include "Camera/PlayerCameraManager.h"
#include "ColosseumArena.h"
#include "ColosseumCrowd.h"
#include "Components/PostProcessComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/LevelStreamingDynamic.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/World.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "PostProcess/PostProcessMaterialInputs.h"
#include "RenderGraphUtils.h"
#include "SceneViewExtension.h"
#include "ScreenPass.h"
#include "TextureResource.h"
#include "UnrealClient.h"

/** Copies the tonemapped picture of the next rendered frame into a render target, once per request. */
class FFrameCopy : public FSceneViewExtensionBase
{
public:
	FFrameCopy(const FAutoRegister& AutoRegister) : FSceneViewExtensionBase(AutoRegister) {}

	void Request(FTextureRenderTargetResource* InTarget)
	{
		bDone = false;
		ENQUEUE_RENDER_COMMAND(ColosseumFrameCopy)([this, InTarget](FRHICommandListImmediate&) { Target = InTarget; });
	}

	bool IsDone() const { return bDone; }

	virtual void SetupViewFamily(FSceneViewFamily&) override {}
	virtual void SetupView(FSceneViewFamily&, FSceneView&) override {}
	virtual void BeginRenderViewFamily(FSceneViewFamily&) override {}

	virtual void SubscribeToPostProcessingPass(EPostProcessingPass Pass, const FSceneView&, FPostProcessingPassDelegateArray& Callbacks, bool) override
	{
		if (Pass == EPostProcessingPass::Tonemap && Target)
		{
			Callbacks.Add(FPostProcessingPassDelegate::CreateRaw(this, &FFrameCopy::Copy));
		}
	}

private:
	FScreenPassTexture Copy(FRDGBuilder& GraphBuilder, const FSceneView& View, const FPostProcessMaterialInputs& Inputs)
	{
		const FScreenPassTexture Picture = FScreenPassTexture::CopyFromSlice(GraphBuilder, Inputs.GetInput(EPostProcessMaterialInput::SceneColor));
		if (Target && Picture.IsValid())
		{
			FRDGTextureRef Out = GraphBuilder.RegisterExternalTexture(CreateRenderTarget(Target->GetRenderTargetTexture(), TEXT("ColosseumOldPicture")));
			AddDrawTexturePass(GraphBuilder, FScreenPassViewInfo(View), Picture, FScreenPassRenderTarget(Out, ERenderTargetLoadAction::ENoAction));
			Target = nullptr;
			bDone = true;
		}
		return Inputs.ReturnUntouchedSceneColorForPostProcessing(GraphBuilder);
	}

	FTextureRenderTargetResource* Target = nullptr;   // render thread
	std::atomic<bool> bDone = false;
};

AColosseumTime::AColosseumTime()
{
	PrimaryActorTick.bCanEverTick = true;
	Post = CreateDefaultSubobject<UPostProcessComponent>(TEXT("Post"));
	Post->bUnbound = true;
	RootComponent = Post;
}

void AColosseumTime::BeginPlay()
{
	Super::BeginPlay();
	auto Load = [this](const TCHAR* Map)
	{
		ULevelStreamingDynamic::FLoadLevelInstanceParams Params(GetWorld(), Map, FTransform::Identity);
		Params.bInitiallyVisible = false;
		bool bOk = false;
		ULevelStreamingDynamic* Level = ULevelStreamingDynamic::LoadLevelInstance(Params, bOk);
		UE_CLOG(!bOk, LogTemp, Error, TEXT("Colosseum: cannot load %s"), Map);
		return Level;
	};
#if PLATFORM_WASM
	// The browser version's copies, with lighter architecture (ue/scripts/web_arch.py)
	const bool bWebMaps = true;
#else
	// -ColosseumWebMaps: the browser's copies on the Mac too, only to walk-test their collision (never in the Mac app)
	const bool bWebMaps = FParse::Param(FCommandLine::Get(), TEXT("ColosseumWebMaps"));
#endif
	PastLevel = Load(bWebMaps ? TEXT("/Game/Web/Maps/Past") : TEXT("/Game/Maps/Past"));
	RuinLevel = Load(bWebMaps ? TEXT("/Game/Web/Maps/Ruin") : TEXT("/Game/Maps/Ruin"));
	if (bWebMaps)
	{
		// their architecture collision ships as compact mesh data and is cooked now (ColosseumWebCollision.h)
		AColosseumWebCollision::Start(GetWorld(), {PastLevel.Get(), RuinLevel.Get()});
	}
	Crowd = GetWorld()->SpawnActor<AColosseumCrowd>();
	Arena = GetWorld()->SpawnActor<AColosseumArena>();
	Arena->SetCrowd(Crowd);
	OldPicture = NewObject<UTextureRenderTarget2D>(this);
	OldPicture->RenderTargetFormat = RTF_RGB10A2;
	OldPicture->InitAutoFormat(1280, 720);
	if (UMaterialInterface* M = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_TimeWave.M_TimeWave")))
	{
		Dissolve = UMaterialInstanceDynamic::Create(M, this);
		Dissolve->SetTextureParameterValue(TEXT("OldPicture"), OldPicture);
		// On for the first frames with the wave already past everything, so it shows nothing. Its
		// pipeline is then ready: on the very first switch the frozen picture came up some frames late
		// and the new state showed through before it (bench1, 2026-12-14).
		Dissolve->SetScalarParameterValue(TEXT("Radius"), 1.0e7f);
		Post->Settings.AddBlendable(Dissolve, 1.0f);
	}
	Copier = FSceneViewExtensions::NewExtension<FFrameCopy>();
	ApplyVisibility();
}

void AColosseumTime::EndPlay(const EEndPlayReason::Type Reason)
{
	FlushRenderingCommands();
	Copier.Reset();
	Super::EndPlay(Reason);
}

bool AColosseumTime::IsReady() const
{
	const ULevelStreamingDynamic* Level = bPast ? PastLevel : RuinLevel;
	const ULevelStreamingDynamic* Other = bPast ? RuinLevel : PastLevel;
	return Level && Other && Level->IsLevelLoaded() && Other->IsLevelLoaded() && Level->IsLevelVisible() && !Other->IsLevelVisible()
		&& AColosseumWebCollision::IsDone(GetWorld());
}

void AColosseumTime::ApplyVisibility()
{
	if (PastLevel && RuinLevel)
	{
		PastLevel->SetShouldBeVisible(bPast);
		RuinLevel->SetShouldBeVisible(!bPast);
	}
	if (Crowd)
	{
		Crowd->SetShown(bPast && bGhosts);
	}
	if (Arena)
	{
		Arena->SetShown(bPast && bGhosts);
	}
}

void AColosseumTime::SetPast(bool bInPast)
{
	const bool bChanged = bPast != bInPast;
	bPast = bInPast;
	ApplyVisibility();
	if (bChanged)
	{
		OnStateChanged.Broadcast(bPast);
	}
}

void AColosseumTime::SetGhosts(bool bOn)
{
	bGhosts = bOn;
	ApplyVisibility();
}

void AColosseumTime::SetInputLocked(bool bLocked) const
{
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		PC->SetIgnoreMoveInput(bLocked);
		PC->SetIgnoreLookInput(bLocked);
	}
}

void AColosseumTime::Switch()
{
	if (Stage != EStage::Idle || PrewarmFrames > 0 || !IsReady())
	{
		return;
	}
	if (!Dissolve || !Copier || !GEngine->GameViewport)
	{
		SetPast(!bPast);
		return;
	}
	FIntPoint Size = GEngine->GameViewport->Viewport->GetSizeXY();
	if (OldPicture->SizeX != Size.X || OldPicture->SizeY != Size.Y)
	{
		OldPicture->ResizeTarget(Size.X, Size.Y);
	}
	SetInputLocked(true);
	Copier->Request(OldPicture->GameThread_GetRenderTargetResource());
	Stage = EStage::Copy;
	StageFrames = 0;
	SwitchStart = FPlatformTime::Seconds();
	LongestFrame = 0.0f;
}

void AColosseumTime::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (PrewarmFrames > 0 && IsReady() && --PrewarmFrames == 0 && Dissolve)
	{
		Post->Settings.WeightedBlendables.Array[0].Weight = 0.0f;
	}
	if (Stage == EStage::Idle)
	{
		return;
	}
	++StageFrames;
	LongestFrame = FMath::Max(LongestFrame, static_cast<float>(FApp::GetDeltaTime()));
	switch (Stage)
	{
	case EStage::Copy:
		if (Copier->IsDone())
		{
			Dissolve->SetScalarParameterValue(TEXT("Radius"), -1000.0f);
			Post->Settings.WeightedBlendables.Array[0].Weight = 1.0f;
			Stage = EStage::Swap;
			StageFrames = 0;
		}
		break;
	case EStage::Swap:
		if (StageFrames == 2)   // the copy has been on screen for a frame
		{
			SetPast(!bPast);
			GetWorld()->FlushLevelStreaming(EFlushLevelStreamingType::Visibility);   // one hitch, behind the frozen picture
			OnSwapped.Broadcast();
			UE_LOG(LogTemp, Display, TEXT("Colosseum: copied and swapped after %.2f s"), FPlatformTime::Seconds() - SwitchStart);
		}
		if (StageFrames > 2 && IsReady())
		{
			Stage = EStage::Settle;
			StageFrames = 0;
		}
		break;
	case EStage::Settle:
		if (StageFrames >= 6 && StageFrames <= 9)   // a camera cut makes the exposure jump to the new state's, unseen
		{
			if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
			{
				PC->PlayerCameraManager->SetGameCameraCutThisFrame();
			}
		}
		if (StageFrames >= SettleFrames)
		{
			UE_LOG(LogTemp, Display, TEXT("Colosseum: settled after %.2f s"), FPlatformTime::Seconds() - SwitchStart);
			Stage = EStage::Wave;
			WaveTime = 0.0f;
		}
		break;
	case EStage::Wave:
	{
		WaveTime += DeltaSeconds;
		const float A = FMath::Clamp(WaveTime / WaveSeconds, 0.0f, 1.0f);
		// Slow near the visitor, then out to the horizon. The sky counts as up to 625 m away (500 m and the
		// noise in M_TimeWave) and the soft edge is a quarter of the radius, so it needs 835 m to finish;
		// with 600 m the sky and the awning were still old at the end and changed in one frame.
		Dissolve->SetScalarParameterValue(TEXT("Radius"), 90000.0f * A * A * A);
		if (A >= 1.0f)
		{
			Post->Settings.WeightedBlendables.Array[0].Weight = 0.0f;
			SetInputLocked(false);
			Stage = EStage::Idle;
			UE_LOG(LogTemp, Display, TEXT("Colosseum: switched to %s in %.2f s, longest frame %.0f ms"), bPast ? TEXT("past") : TEXT("ruin"),
				FPlatformTime::Seconds() - SwitchStart, LongestFrame * 1000.0f);
		}
		break;
	}
	default:
		break;
	}
}
