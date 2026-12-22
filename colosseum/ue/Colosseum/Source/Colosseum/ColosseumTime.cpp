#include "ColosseumTime.h"
#include "ColosseumWebCollision.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/SkyLightComponent.h"
#include "Engine/SkyLight.h"
#include "EngineUtils.h"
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
#if PLATFORM_WASM
#include "WasmPageBridge.h"
#endif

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

ULevelStreamingDynamic* AColosseumTime::LoadState(bool bPastState)
{
	const TCHAR* Map = bPastState ? (bWebMaps ? TEXT("/Game/Web/Maps/Past") : TEXT("/Game/Maps/Past"))
		: (bWebMaps ? TEXT("/Game/Web/Maps/Ruin") : TEXT("/Game/Maps/Ruin"));
	ULevelStreamingDynamic::FLoadLevelInstanceParams Params(GetWorld(), Map, FTransform::Identity);
	Params.bInitiallyVisible = false;
	bool bOk = false;
	ULevelStreamingDynamic* Level = ULevelStreamingDynamic::LoadLevelInstance(Params, bOk);
	UE_CLOG(!bOk, LogTemp, Error, TEXT("Colosseum: cannot load %s"), Map);
	if (Level && bWebMaps)
	{
		// their architecture collision ships as compact mesh data and is cooked now (ColosseumWebCollision.h)
		(bPastState ? PastCollision : RuinCollision) = AColosseumWebCollision::Start(GetWorld(), {Level});
	}
	return Level;
}

void AColosseumTime::BeginPlay()
{
	Super::BeginPlay();
#if PLATFORM_WASM
	// The browser version's copies, with lighter architecture (ue/scripts/web_arch.py)
	bWebMaps = true;
	// The ruin (today) loads after the page's ready, or at once when it is the state shown (Tick): the page's ready waits
	// for every package loading, so with both states at the start the visitor waited for the ruin too (load33).
	// -ColosseumRuinAtStart: both at the start, as before (comparisons)
	bRuinLater = !FParse::Param(FCommandLine::Get(), TEXT("ColosseumRuinAtStart"));
#else
	// -ColosseumWebMaps: the browser's copies on the Mac too, only to walk-test their collision (never in the Mac app)
	bWebMaps = FParse::Param(FCommandLine::Get(), TEXT("ColosseumWebMaps"));
#endif
	PastLevel = LoadState(true);
	if (!bRuinLater)
	{
		RuinLevel = LoadState(false);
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
#if PLATFORM_WASM
	// The browser renderer has no Lumen GI and no sky occlusion, so the blue sky light reached every interior
	// unshadowed and the corridors, stairs and doorways looked flat and blue next to the Mac. A warm tint on the sky light
	// (look sample A, load33, chosen by the user on 2026-12-22) takes most of the blue out indoors and leaves the
	// outdoors almost unchanged. The one sky light is in the persistent map (Web/Maps/Colosseum), not in a state's level,
	// so it is already here and the ruin, loaded later, gets the tint too.
	for (TActorIterator<ASkyLight> It(GetWorld()); It; ++It)
	{
		if (USkyLightComponent* Sky = It->GetLightComponent())
		{
			Sky->SetLightColor(FLinearColor(1.0f, 0.80f, 0.62f));
			UE_LOG(LogTemp, Display, TEXT("Colosseum: sky light %s tinted %s"), *It->GetName(), *Sky->GetLightColor().ToString());
		}
	}
#endif
#if !UE_BUILD_SHIPPING
	ApplyLookSamples();
#endif
}

#if !UE_BUILD_SHIPPING
void AColosseumTime::ApplyLookSamples()
{
	// Look samples only (load33: shaded interiors on the web; no Lumen there, so the sky light alone lights them):
	// -ColosseumSkyScale=<x> scales the sky light, -ColosseumSkyTint=r,g,b tints it, -ColosseumSkyLower=r,g,b gives it a
	// solid lower hemisphere of that colour, -ColosseumAO=<intensity>,<radius cm>[,<power>] overrides the ambient occlusion
	const TCHAR* Cmd = FCommandLine::Get();
	auto Vec = [Cmd](const TCHAR* Key, FLinearColor& Out)
	{
		FString V;
		if (!FParse::Value(Cmd, Key, V, false))
		{
			return false;
		}
		TArray<FString> P;
		V.ParseIntoArray(P, TEXT(","));
		Out = FLinearColor(P.IsValidIndex(0) ? FCString::Atof(*P[0]) : 1.f, P.IsValidIndex(1) ? FCString::Atof(*P[1]) : 1.f,
			P.IsValidIndex(2) ? FCString::Atof(*P[2]) : 1.f, 1.f);
		return true;
	};
	float Scale = 1.f;
	const bool bScale = FParse::Value(Cmd, TEXT("ColosseumSkyScale="), Scale);
	FLinearColor Tint, Lower, AO;
	const bool bTint = Vec(TEXT("ColosseumSkyTint="), Tint);
	const bool bLower = Vec(TEXT("ColosseumSkyLower="), Lower);
	if (bScale || bTint || bLower)
	{
		for (TActorIterator<ASkyLight> It(GetWorld()); It; ++It)
		{
			USkyLightComponent* Sky = It->GetLightComponent();
			if (!Sky)
			{
				continue;
			}
			if (bScale)
			{
				Sky->SetIntensity(Sky->Intensity * Scale);
			}
			if (bTint)
			{
				Sky->SetLightColor(Tint);
			}
			if (bLower)
			{
				Sky->bLowerHemisphereIsBlack = true;
				Sky->SetLowerHemisphereColor(Lower);
				Sky->RecaptureSky();
			}
			UE_LOG(LogTemp, Display, TEXT("Colosseum look sample: sky light %s intensity %.3f colour %s lower %s"), *It->GetName(),
				Sky->Intensity, *Sky->GetLightColor().ToString(), bLower ? *Lower.ToString() : TEXT("-"));
		}
	}
	if (Vec(TEXT("ColosseumAO="), AO) && Post)
	{
		Post->Settings.bOverride_AmbientOcclusionIntensity = true;
		Post->Settings.AmbientOcclusionIntensity = AO.R;
		Post->Settings.bOverride_AmbientOcclusionRadius = true;
		Post->Settings.AmbientOcclusionRadius = AO.G;
		if (AO.B != 1.f)
		{
			Post->Settings.bOverride_AmbientOcclusionPower = true;
			Post->Settings.AmbientOcclusionPower = AO.B;
		}
		UE_LOG(LogTemp, Display, TEXT("Colosseum look sample: ambient occlusion %.2f radius %.0f power %.2f"), AO.R, AO.G, AO.B);
	}
}
#endif

void AColosseumTime::EndPlay(const EEndPlayReason::Type Reason)
{
	FlushRenderingCommands();
	Copier.Reset();
	Super::EndPlay(Reason);
}

bool AColosseumTime::IsShownReady() const
{
	const ULevelStreamingDynamic* Level = bPast ? PastLevel : RuinLevel;
	const ULevelStreamingDynamic* Other = bPast ? RuinLevel : PastLevel;
	const AColosseumWebCollision* Collision = (bPast ? PastCollision : RuinCollision).Get();
	return Level && Level->IsLevelLoaded() && Level->IsLevelVisible() && (!Other || !Other->IsLevelVisible())
		&& (!Collision || Collision->IsFinished());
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
	if (PastLevel && (RuinLevel || bRuinLater))
	{
		PastLevel->SetShouldBeVisible(bPast);
	}
	if (RuinLevel && PastLevel)
	{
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
	if (Stage == EStage::Idle && bRuinLater && (!IsReady() || PrewarmFrames > 0))
	{
		// web: the other state is still loading; the switch follows once it is there (Tick), a second press calls it off
		bSwitchWaiting = !bSwitchWaiting;
		UE_LOG(LogTemp, Display, TEXT("Colosseum: switch %s"), bSwitchWaiting ? TEXT("waits for the other state") : TEXT("called off"));
		return;
	}
	bSwitchWaiting = false;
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
	if (bRuinLater && !RuinLevel)
	{
#if PLATFORM_WASM
		const bool bPageReady = FWasmPageBridge::IsReady();
#else
		const bool bPageReady = true;
#endif
		// after the page's ready, or at once when the ruin is the state wanted (a fixture's start, a test's switch)
		if (bPageReady || !bPast)
		{
			RuinLevel = LoadState(false);
			UE_LOG(LogTemp, Display, TEXT("Colosseum: the ruin's level loads now (%s)"), bPast ? TEXT("after the page's ready") : TEXT("shown"));
			ApplyVisibility();
		}
	}
	if (bSwitchWaiting && Stage == EStage::Idle && PrewarmFrames == 0 && IsReady())
	{
		UE_LOG(LogTemp, Display, TEXT("Colosseum: the other state is there, the switch follows"));
		Switch();
	}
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
