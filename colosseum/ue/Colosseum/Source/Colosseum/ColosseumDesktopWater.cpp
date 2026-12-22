#include "ColosseumDesktopWater.h"

#include "GeometryCacheComponent.h"
#include "Engine/StaticMeshActor.h"
#include "EngineUtils.h"
#include "Components/PrimitiveComponent.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "NiagaraComponent.h"
#include "NiagaraSystem.h"
#include "NiagaraSimCache.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture2D.h"
#include "StaticMeshResources.h"
#include "Materials/MaterialInterface.h"
#include "UObject/Package.h"
#include "Misc/PackageName.h"
#include "UObject/UObjectHash.h"
#if WITH_EDITOR
#include "UObject/SavePackage.h"
#include "StaticMeshAttributes.h"
#include "MeshDescription.h"
#endif
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "HAL/IConsoleManager.h"
#include "Containers/Ticker.h"
#include "Engine/Level.h"
#include "ConvexVolume.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/UObjectIterator.h"
#if WITH_EDITOR
#include "Interfaces/ITargetPlatform.h"
#endif

namespace
{
	// the wedges in play (for the most-facing selection and the status lines)
	TArray<TWeakObjectPtr<AColosseumDesktopWater>> GWedges;
	FTSTicker::FDelegateHandle GStatusHandle;
	double GLogStart = -1.0;

	FString LogPath() { return FPaths::ProjectSavedDir() / TEXT("fountain_live.log"); }
	void AppendLog(const FString& Line)
	{
		FFileHelper::SaveStringToFile(Line, *LogPath(), FFileHelper::EEncodingOptions::AutoDetect, &IFileManager::Get(), FILEWRITE_Append);
	}
}

AColosseumDesktopWater::AColosseumDesktopWater()
{
	if (UGeometryCacheComponent* Cache = GetGeometryCacheComponent())
	{
		Cache->SetCastShadow(false);
	}
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bStartWithTickEnabled = false;
	PrimaryActorTick.TickInterval = 0.5f;
}

bool AColosseumDesktopWater::HideReplaced()
{
	bool bFound = false;
	for (TActorIterator<AStaticMeshActor> It(GetWorld()); It; ++It)
	{
		UStaticMeshComponent* Mesh = It->GetStaticMeshComponent();
		if (Mesh && PoolMesh && Mesh->GetStaticMesh() == PoolMesh && PoolDataIndex >= 0)
		{
			Mesh->SetCustomPrimitiveDataFloat(PoolDataIndex, 1.f);   // the pool's Mac foam, waves and mirrored sheets
		}
		if (Mesh && Mesh->GetStaticMesh() == HideMesh)
		{
			if (MacDataIndex >= 0)
			{
				Mesh->SetCustomPrimitiveDataFloat(MacDataIndex, 1.f);   // no dithered mist: the splash system has its own
			}
			if (SwitchDistance > 0.f)
			{
				// the far form: keep the mesh, but draw it only beyond the switch distance
				Mesh->MinDrawDistance = SwitchDistance;
				Mesh->MarkRenderStateDirty();
			}
			else if (HideMeshDataIndex >= 0)
			{
				Mesh->SetCustomPrimitiveDataFloat(HideMeshDataIndex, 1.f);
			}
			else
			{
				It->SetActorHiddenInGame(true);
			}
			bFound = true;
		}
	}
	return bFound;
}

void AColosseumDesktopWater::UpdateNear()
{
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (!PC || !PC->PlayerCameraManager) return;
	const FVector Eye = PC->PlayerCameraManager->GetCameraLocation();
	for (AActor* Near : NearActors)
	{
		if (!Near) continue;
		const int32 State = FVector::Dist(Eye, Near->GetActorLocation()) <= SwitchDistance ? 1 : 0;
		if (State == NearState) continue;
		TArray<UActorComponent*> Comps;
		Near->GetComponents(Comps);
		for (UActorComponent* Comp : Comps)
		{
			if (!Comp->IsA<UPrimitiveComponent>()) continue;
			if (State) Comp->Activate(false); else Comp->Deactivate();
		}
	}
	NearState = FVector::Dist(Eye, GetActorLocation()) <= SwitchDistance ? 1 : 0;
}

void AColosseumDesktopWater::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// the level hidden (the switch to today): nothing of the fountain runs; the live fall is stopped, the cache drawn again
	// when it comes back. (Actors of a hidden level normally do not tick at all; this covers the frames of the switch.)
	const bool bShown = GetLevel() && GetLevel()->bIsVisible;
	if (bShown != bLevelShown)
	{
		bLevelShown = bShown;
		if (!bShown)
		{
			StopLive(TEXT("hidden"));
			if (bSplashOn)
			{
				for (UNiagaraComponent* S : Splashes) if (S) S->DeactivateImmediate();
				bSplashOn = false;
			}
		}
		Note(bShown ? TEXT("level shown") : TEXT("level hidden"));
	}
	if (!bShown) return;
	Waited += DeltaSeconds;
	UpdateCacheTick();
	if (!bHideDone && HideMesh)
	{
		// The 130 AD level is a dynamic level instance and can turn visible well after BeginPlay (shader warm-up,
		// the other state loading first), so keep looking for up to ten minutes, twice a second.
		const bool bHidden = HideReplaced();
		if (bHidden || Waited > 600.f)
		{
			UE_LOG(LogTemp, Display, TEXT("[colosseum] desktop water: %s %s after %.1f s (switch %.0f cm)"),
				bHidden ? (SwitchDistance > 0.f ? TEXT("set far-only") : TEXT("hid")) : TEXT("did not find"), *GetNameSafe(HideMesh),
				Waited, SwitchDistance);
			bHideDone = true;
		}
	}
	const bool bWatchNear = SwitchDistance > 0.f && bDeactivateNearBeyond && NearActors.Num() > 0;
	if (bWatchNear)
	{
		UpdateNear();
	}
	if (Live)
	{
		UpdateLive(DeltaSeconds);
	}
	else if (bReplay)
	{
		UpdateReplay(DeltaSeconds);
	}
	if (Splashes.Num() > 0)
	{
		UpdateSplash();
	}
	if (Recorder)
	{
		UpdateRecord(DeltaSeconds);
	}
	if ((bHideDone || !HideMesh) && !bWatchNear && !Live && !bReplay && Splashes.Num() == 0 && !Recorder && !bFreeze && FarHz <= 0.f)
	{
		SetActorTickEnabled(false);
	}
}

void AColosseumDesktopWater::BeginPlay()
{
	Super::BeginPlay();
	// -FountainSwitch=<cm> overrides a configured switch (for look passes and benches without a content rebuild)
	float SwitchOverride = 0.f;
	if (SwitchDistance > 0.f && FParse::Value(FCommandLine::Get(), TEXT("FountainSwitch="), SwitchOverride) && SwitchOverride > 0.f)
	{
		SwitchDistance = SwitchOverride;
		UE_LOG(LogTemp, Display, TEXT("[colosseum] desktop water: switch distance %.0f cm from the command line"), SwitchDistance);
	}
	if (SwitchDistance > 0.f)
	{
		// the near form: drawn only within the switch distance
		for (AActor* Near : NearActors)
		{
			if (!Near) continue;
			TArray<UPrimitiveComponent*> Prims;
			Near->GetComponents(Prims);
			for (UPrimitiveComponent* Prim : Prims)
			{
				Prim->SetCullDistance(SwitchDistance);
			}
		}
	}
	GWedges.AddUnique(this);
	bLog = FParse::Param(FCommandLine::Get(), TEXT("FountainLog"));
	int32 Switch = 1;
	// -FountainFix=0|1: fx.FlipMetalFix.Enable (Shipping reads no cvars from the command line or the user's config)
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainFix="), Switch))
	{
		if (IConsoleVariable* Fix = IConsoleManager::Get().FindConsoleVariable(TEXT("fx.FlipMetalFix.Enable"))) Fix->Set(Switch, ECVF_SetByCode);
	}
	// -FountainFreeze=0: the cache plays on while out of sight (default: it stops decoding until it is drawn again)
	Switch = 1;
	FParse::Value(FCommandLine::Get(), TEXT("FountainFreeze="), Switch);
	bFreeze = Switch != 0;
	FParse::Value(FCommandLine::Get(), TEXT("FountainFarHz="), FarHz);
	Switch = 1;
	FParse::Value(FCommandLine::Get(), TEXT("FountainSeen="), Switch);
	bSeenGate = Switch != 0;
	// -FountainBaked=0: no baked cache and no live fall; the masked sheets draw in full (the web's and the old Mac form)
	Switch = 1;
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainBaked="), Switch) && Switch == 0)
	{
		if (UGeometryCacheComponent* Cache = GetGeometryCacheComponent())
		{
			Cache->Stop();
			Cache->SetVisibility(false);
			Cache->SetComponentTickEnabled(false);
		}
		Note(TEXT("baked off"));
		return;
	}
	if (bLog && !GStatusHandle.IsValid())
	{
		GLogStart = FPlatformTime::Seconds();
		GStatusHandle = FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateStatic(&AColosseumDesktopWater::LogStatus), 2.f);
	}
	// -FountainMacLook=0: the pool, mist and splash as before fount37 (the web's look: rings from the threads, dithered
	// mist, no splash system), for before-and-after comparisons
	Switch = 1;
	FParse::Value(FCommandLine::Get(), TEXT("FountainMacLook="), Switch);
	if (Switch == 0)
	{
		MacDataIndex = -1;
		PoolMesh = nullptr;
		SplashSystems.Empty();
	}
	Switch = 1;
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainSplash="), Switch) && Switch == 0) SplashSystems.Empty();
	bHideDone = !HideMesh || HideReplaced();
	StartLive();
	FString RecordSystem = TEXT("/Game/Fountain/Live/NS_FlipFall_HQ.NS_FlipFall_HQ");
	if (HideMesh && FParse::Value(FCommandLine::Get(), TEXT("FountainRecord="), RecordPath))
	{
		FParse::Value(FCommandLine::Get(), TEXT("FountainRecordSystem="), RecordSystem);
		if (UNiagaraSystem* System = LoadObject<UNiagaraSystem>(nullptr, *RecordSystem))
		{
			Recorder = NewObject<UNiagaraComponent>(this, TEXT("Recorder"));
			Recorder->SetAutoActivate(false);
			Recorder->SetupAttachment(GetGeometryCacheComponent());
			Recorder->SetRelativeLocation(LiveOffset);
			Recorder->SetRelativeRotation(FRotator(0.0, LiveYaw, 0.0));
			Recorder->SetCastShadow(false);
			Recorder->SetAsset(System);
			Recorder->RegisterComponent();
			Recorder->SetVariableVec3(FName(TEXT("World Grid Extents")), LiveExtents);
			Recorder->SetVariableFloat(FName(TEXT("Water Height")), 0.f);
			Recorder->Activate(true);
			PrimaryActorTick.TickInterval = 0.f;
			UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain record: %s from %s"), *RecordPath, *RecordSystem);
		}
		else
		{
			UE_LOG(LogTemp, Error, TEXT("[colosseum] fountain record: no system %s"), *RecordSystem);
		}
	}
	for (UNiagaraSystem* System : SplashSystems)
	{
		if (!System) continue;
		UNiagaraComponent* S = NewObject<UNiagaraComponent>(this);
		S->SetAutoActivate(false);
		S->SetupAttachment(GetRootComponent());
		S->SetRelativeLocation(FVector(0.0, -AxisRadius, 0.0));   // the fountain's axis, on the pool's surface
		S->SetCastShadow(false);
		S->SetAsset(System);
		S->RegisterComponent();
		Splashes.Add(S);
		PrimaryActorTick.TickInterval = 0.f;
	}
	if (RingMesh && SplashSystems.Num() > 0)
	{
		// the struck water's denser surface (BuildRingMesh), just over the pool's own and drawn by the same material
		Ring = NewObject<UStaticMeshComponent>(this, TEXT("ImpactRing"));
		Ring->SetupAttachment(GetRootComponent());
		Ring->SetUsingAbsoluteRotation(true);
		Ring->SetWorldRotation(FRotator::ZeroRotator);
		Ring->SetRelativeLocation(FVector(0.0, -AxisRadius, 0.0));
		Ring->SetWorldLocation(Ring->GetComponentLocation() + FVector(0.0, 0.0, RingLift));
		Ring->SetStaticMesh(RingMesh);
		Ring->SetMobility(EComponentMobility::Movable);
		Ring->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Ring->SetCastShadow(false);
		Ring->LDMaxDrawDistance = SplashDistance;
		Ring->SetCustomPrimitiveDataFloat(0, 1.f);   // "Mac": the sheets' foam, waves and churn
		Ring->RegisterComponent();
	}
	if (bFreeze || FarHz > 0.f || !bHideDone || Live || Splashes.Num() > 0 || Recorder || (SwitchDistance > 0.f && bDeactivateNearBeyond && NearActors.Num() > 0))
	{
		SetActorTickEnabled(true);
	}
}

void AColosseumDesktopWater::EndPlay(const EEndPlayReason::Type Reason)
{
	GWedges.Remove(this);
	GWedges.RemoveAll([](const TWeakObjectPtr<AColosseumDesktopWater>& W) { return !W.IsValid(); });
	if (GWedges.Num() == 0 && GStatusHandle.IsValid())
	{
		FTSTicker::GetCoreTicker().RemoveTicker(GStatusHandle);
		GStatusHandle.Reset();
	}
	Super::EndPlay(Reason);
}

void AColosseumDesktopWater::UpdateCacheTick()
{
	// a playing cache decodes and uploads a frame every tick whether or not it is seen; stop it while it is not drawn
	UGeometryCacheComponent* Cache = GetGeometryCacheComponent();
	if ((!bFreeze && FarHz <= 0.f) || !Cache || (CacheCheck += GetWorld()->GetDeltaSeconds()) < 0.25f) return;
	CacheCheck = 0.f;
	if (FarHz > 0.f)
	{
		const APlayerController* PC = GetWorld()->GetFirstPlayerController();
		const bool bFar = PC && PC->PlayerCameraManager && FVector::Dist(PC->PlayerCameraManager->GetCameraLocation(), GetActorLocation()) > 2350.0;
		const float Interval = bFar ? 1.f / FarHz : 0.f;
		if (Interval != CacheInterval)
		{
			CacheInterval = Interval;
			Cache->SetComponentTickInterval(Interval);
		}
	}
	// while the live fall is fully shown the cache is still drawn (with Hold 0, so that the wedge's visibility can be
	// read from it) but nothing of it shows: it need not decode either (-FountainSeen=0: it decodes, the old way)
	// With the replay (always full, Hold 0) the cache shows only beyond CacheFadeStart: while every corner of the wedge's
	// fall is nearer than that, it shows nothing either (fount37's replay left all 16 caches decoding, e.g. with the
	// fountain behind the camera)
	bool bReplayHidden = false;
	if (bReplay && Hold <= 0.f)
	{
		const APlayerController* PC = GetWorld()->GetFirstPlayerController();
		if (PC && PC->PlayerCameraManager)
		{
			const FVector Eye = PC->PlayerCameraManager->GetCameraLocation();
			const FBox Box = FBox(FVector(-130.0, -120.0, -30.0), FVector(130.0, 170.0, 460.0)).TransformBy(GetActorTransform());
			double Far2 = 0.0;
			for (int32 c = 0; c < 8; ++c)
			{
				const FVector P((c & 1) ? Box.Max.X : Box.Min.X, (c & 2) ? Box.Max.Y : Box.Min.Y, (c & 4) ? Box.Max.Z : Box.Min.Z);
				Far2 = FMath::Max(Far2, FVector::DistSquared(Eye, P));
			}
			bReplayHidden = Far2 < double(CacheFadeStart) * CacheFadeStart;
		}
	}
	const bool bHidden = bSeenGate && ((Live && LiveState == ELive::On && Hold <= 0.f) || bReplayHidden);
	const bool bSeen = (!bFreeze || Cache->WasRecentlyRendered(0.3f)) && !bHidden;
	if (bSeen != bCacheTicking)
	{
		bCacheTicking = bSeen;
		Cache->SetComponentTickEnabled(bSeen);
	}
}

bool AColosseumDesktopWater::LogStatus(float)
{
	// -FountainLog, every 2 s: what of the fountain runs (wedges ticking, live falls active, Niagara components active
	// anywhere, caches decoding), to check that nothing runs while the past is hidden
	int32 Wedges = 0, Shown = 0, Ticking = 0, LiveOn = 0, Paused = 0, Caches = 0;
	for (const TWeakObjectPtr<AColosseumDesktopWater>& W : GWedges)
	{
		if (!W.IsValid()) continue;
		++Wedges;
		Shown += W->GetLevel() && W->GetLevel()->bIsVisible;
		Ticking += W->IsActorTickEnabled();
		LiveOn += W->Live && W->Live->IsActive();
		Paused += W->Live && W->Live->IsActive() && W->bLivePaused;
		const UGeometryCacheComponent* Cache = W->GetGeometryCacheComponent();
		Caches += Cache && Cache->IsRegistered() && Cache->IsComponentTickEnabled() && Cache->IsPlaying();
	}
	int32 Niagara = 0;
	for (TObjectIterator<UNiagaraComponent> It; It; ++It)
	{
		Niagara += It->IsRegistered() && It->IsActive() && !It->HasAnyFlags(RF_ClassDefaultObject);
	}
	AppendLog(FString::Printf(TEXT("%.2f status wedges %d shown %d ticking %d live %d niagara_active %d caches_playing %d paused %d\n"),
		FPlatformTime::Seconds() - GLogStart, Wedges, Shown, Ticking, LiveOn, Niagara, Caches, Paused));
	return true;
}

void AColosseumDesktopWater::StopLive(const TCHAR* Why)
{
	if (Live && (LiveState != ELive::Off || Live->IsActive()))
	{
		Live->DeactivateImmediate();
		Live->SetVisibility(true);
		Note(Why);
	}
	if (bReplay)
	{
		if (VatA) VatA->SetVisibility(false);
		if (VatB) VatB->SetVisibility(false);
		bVatBShown = false;
	}
	bLivePaused = bUnseenPaused = bTurnPaused = false;
	LiveState = ELive::Off;
	SetHold(1.f);
}

#if WITH_EDITOR
bool AColosseumDesktopWater::NeedsLoadForTargetPlatform(const ITargetPlatform* TargetPlatform) const
{
	if (TargetPlatform && TargetPlatform->IniPlatformName().StartsWith(TEXT("Wasm")))
	{
		return false;
	}
	return Super::NeedsLoadForTargetPlatform(TargetPlatform);
}
#endif

void AColosseumDesktopWater::Note(const TCHAR* What) const
{
	// -FountainLog: one line per change of the live form, in Saved/fountain_live.log (Shipping has no log)
	if (!bLog) return;
	AppendLog(FString::Printf(TEXT("%.2f %s %s hold %.2f\n"), GetWorld() ? GetWorld()->GetTimeSeconds() : 0.0, *GetActorNameOrLabel(), What, Hold));
}

void AColosseumDesktopWater::StartLive()
{
	if (!LiveSystem || Live) return;
	// -FountainLive=<cm> overrides the live distance (0: no live form, the cache everywhere); -FountainFill=<s> the fill time
	float Value = 0.f;
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainLive="), Value)) LiveDistance = FMath::Max(0.f, Value);
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainFill="), Value)) FillTime = FMath::Max(0.f, Value);
	// -FountainMaxLive=<n>: at most n live wedges at once; -FountainSystem=<k>: LiveVariants[k-1] in place of LiveSystem;
	// -FountainExtentY=<cm>: the grid's width along the drip edge (for a narrower variant)
	int32 Count = 0;
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainMaxLive="), Count)) MaxLive = FMath::Max(0, Count);
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainSystem="), Count) && LiveVariants.IsValidIndex(Count - 1) && LiveVariants[Count - 1])
	{
		LiveSystem = LiveVariants[Count - 1];
	}
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainExtentY="), Value) && Value > 0.f) LiveExtents.Y = Value;
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainSimHz="), Value)) SimHz = FMath::Max(0.f, Value);
	if (LiveDistance <= 0.f) return;
	UGeometryCacheComponent* Cache = GetGeometryCacheComponent();
	if (!Cache) return;
	for (int32 i = 0; i < Cache->GetNumMaterials(); ++i)
	{
		if (UMaterialInstanceDynamic* Mid = Cache->CreateDynamicMaterialInstance(i))
		{
			HoldMaterials.Add(Mid);
		}
	}
	SetHold(1.f);
	int32 Replay = 1;
	FParse::Value(FCommandLine::Get(), TEXT("FountainReplay="), Replay);
	if (Replay != 0 && ReplayMesh && ReadReplay())
	{
		// the recording in place of the simulation: full at once, nothing to fill, take turns over or limit; the cache
		// shows only beyond the band, as behind a full live fall
		bReplay = true;
		VatA = MakeVat(TEXT("VatA"));
		VatB = MakeVat(TEXT("VatB"));
		VatB->SetVisibility(false);
		ReplayClock = double(ReplayPhase) * (VatFrames - VatPre) / ReplayFps;
		SetHold(0.f);
		LiveState = ELive::On;
		PrimaryActorTick.TickInterval = 0.f;
		return;
	}
	Live = MakeLive(TEXT("Live"), LiveSystem);
	PrimaryActorTick.TickInterval = 0.f;   // the hold fades every frame
}

UNiagaraComponent* AColosseumDesktopWater::MakeLive(const TCHAR* Name, UNiagaraSystem* System)
{
	UNiagaraComponent* C = NewObject<UNiagaraComponent>(this, Name);
	C->SetAutoActivate(false);
	C->SetupAttachment(GetGeometryCacheComponent());
	C->SetRelativeLocation(LiveOffset);
	C->SetRelativeRotation(FRotator(0.0, LiveYaw, 0.0));
	C->SetCastShadow(false);
	C->SetAsset(System);
	C->RegisterComponent();
	C->SetVariableVec3(FName(TEXT("World Grid Extents")), LiveExtents);
	C->SetVariableFloat(FName(TEXT("Water Height")), 0.f);
	if (LiveHideIndex >= 0) C->SetCustomPrimitiveDataFloat(LiveHideIndex, 0.f);
	return C;
}

bool AColosseumDesktopWater::ReadReplay()
{
	// the frames and the rows a frame takes, from the texture's height and the mesh's slots (3 corners a slot)
	UMaterialInterface* Material = ReplayMesh->GetMaterial(0);
	UTexture* Texture = nullptr;
	if (!Material || !Material->GetTextureParameterValue(FHashedMaterialParameterInfo(TEXT("VAT")), Texture) || !Texture)
	{
		UE_LOG(LogTemp, Warning, TEXT("[colosseum] desktop water: replay %s has no VAT texture: live simulation"), *GetNameSafe(ReplayMesh));
		return false;
	}
	UTexture2D* T2 = Cast<UTexture2D>(Texture);
	const FStaticMeshRenderData* RenderData = ReplayMesh->GetRenderData();
	if (!T2 || !RenderData || RenderData->LODResources.Num() == 0) return false;
	const int32 Slots = RenderData->LODResources[0].GetNumTriangles();
	const int32 Width = T2->GetSizeX(), Height = T2->GetSizeY();
	VatRows = Width > 0 ? FMath::DivideAndRoundUp(3 * Slots, Width) : 0;
	VatFrames = VatRows > 0 ? Height / VatRows : 0;
	float Fps = 0.f;
	if (FParse::Value(FCommandLine::Get(), TEXT("FountainReplayFps="), Fps) && Fps > 0.f) ReplayFps = Fps;
	VatPre = FMath::Clamp(FMath::RoundToInt(ReplayBlend * ReplayFps), 0, VatFrames / 3);
	UE_LOG(LogTemp, Display, TEXT("[colosseum] desktop water: %s replays %s: %d slots, %dx%d texture, %d frames (%d run-in) of %d rows at %.0f fps"),
		*GetActorNameOrLabel(), *GetNameSafe(ReplayMesh), Slots, Width, Height, VatFrames, VatPre, VatRows, ReplayFps);
	return VatFrames - VatPre >= 8;
}

UStaticMeshComponent* AColosseumDesktopWater::MakeVat(const TCHAR* Name)
{
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, Name);
	C->SetupAttachment(GetGeometryCacheComponent());
	C->SetRelativeLocation(LiveOffset);
	C->SetRelativeRotation(FRotator(0.0, LiveYaw, 0.0));
	C->SetMobility(EComponentMobility::Movable);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetGenerateOverlapEvents(false);
	C->SetCanEverAffectNavigation(false);
	C->SetCastShadow(false);
	C->bAffectDistanceFieldLighting = false;
	C->bReceivesDecals = false;
	C->LDMaxDrawDistance = LiveDistance;
	C->SetStaticMesh(ReplayMesh);
	C->RegisterComponent();
	C->SetCustomPrimitiveDataFloat(0, 0.f);
	C->SetCustomPrimitiveDataFloat(1, 0.f);
	return C;
}

void AColosseumDesktopWater::UpdateReplay(float DeltaSeconds)
{
	// the texture holds VatPre frames of run-in and then the loop, whose end matches its start (the recorder picks it):
	// the first copy plays the loop; over its last VatPre frames the second copy fades in playing the run-in, which runs
	// straight on into the loop's first frame, where the first copy takes over again in full. Nothing is uploaded: a
	// frame is a row offset in the texture.
	if (!VatA || !VatB || VatFrames - VatPre < 8) return;
	if (Hold != 0.f) SetHold(0.f);   // after the level was hidden and shown again
	if (!VatA->IsVisible()) VatA->SetVisibility(true);
	ReplayClock += DeltaSeconds;
	const int32 Loop = VatFrames - VatPre;
	const double L = Loop / double(ReplayFps);
	double T = FMath::Fmod(ReplayClock, L);
	if (T < 0.0) T += L;
	const int32 I = FMath::Clamp(int32(T * ReplayFps), 0, Loop - 1);
	const int32 FA = VatPre + I;
	const int32 IntoFade = I - (Loop - VatPre);              // >= 0: in the loop's last VatPre frames
	const int32 FB = FMath::Clamp(IntoFade, 0, VatPre - 1);
	const float WB = IntoFade >= 0 ? FMath::SmoothStep(0.f, 1.f, (IntoFade + 1.f) / (VatPre + 1.f)) : 0.f;
	if (FA != LastFrameA)
	{
		LastFrameA = FA;
		VatA->SetCustomPrimitiveDataFloat(1, float(FA * VatRows));
	}
	const bool bShowB = WB > 0.f;
	if (bShowB != bVatBShown)
	{
		bVatBShown = bShowB;
		VatB->SetVisibility(bShowB);
	}
	if (bShowB && FB != LastFrameB)
	{
		LastFrameB = FB;
		VatB->SetCustomPrimitiveDataFloat(1, float(FB * VatRows));
	}
	if (WB != LastWeight)
	{
		LastWeight = WB;
		VatA->SetCustomPrimitiveDataFloat(0, WB);
		VatB->SetCustomPrimitiveDataFloat(0, 1.f - WB);
	}
}

bool AColosseumDesktopWater::WantLive(const FVector& Eye, double* Facing) const
{
	if (Facing) *Facing = -2.0;
	const double Reach = LiveDistance + (LiveState == ELive::Off ? 0.f : LiveHysteresis);
	if (FVector::DistSquared(Eye, GetActorLocation()) > Reach * Reach) return false;
	const FVector Out = GetActorRightVector().GetSafeNormal2D();
	const FVector Axis = GetActorLocation() - Out * AxisRadius;
	const FVector ToEye = (Eye - Axis) * FVector(1.0, 1.0, 0.0);
	const double D = ToEye.Size();
	const double Cos = D > 1.0 ? FVector::DotProduct(Out, ToEye / D) : 1.0;
	if (Facing) *Facing = Cos;
	if (D <= AxisRadius) return true;
	const double Margin = FacingMargin + (LiveState == ELive::Off ? 0.f : 0.05f);
	return Cos > AxisRadius / D - Margin;
}

double AColosseumDesktopWater::Centre(const APlayerCameraManager* Camera) const
{
	// how near the middle of the view this wedge's fall is: the cosine between the view direction and the way to the
	// fall's middle (2 m up, 35 cm out from the drip edge)
	const FVector Mid = GetActorTransform().TransformPosition(FVector(0.0, 35.0, 200.0));
	const FVector To = (Mid - Camera->GetCameraLocation()).GetSafeNormal();
	return FVector::DotProduct(Camera->GetCameraRotation().Vector(), To);
}

void AColosseumDesktopWater::PickLive(const APlayerCameraManager* Camera, UWorld* World)
{
	// once a frame for all wedges: with MaxLive, of the wedges that want to be live (near, on the near side, in view),
	// the MaxLive nearest the middle of the view are picked (-FountainPick=facing: the most squarely facing ones). The
	// picked ones get a bonus, so the choice does not flicker as the camera turns.
	static uint64 Done = 0;
	if (Done == GFrameCounter) return;
	Done = GFrameCounter;
	static const bool bFacing = [] { FString V; return FParse::Value(FCommandLine::Get(), TEXT("FountainPick="), V) && V == TEXT("facing"); }();
	const FVector Eye = Camera->GetCameraLocation();
	TArray<AColosseumDesktopWater*> Want;
	int32 Max = 0;
	for (const TWeakObjectPtr<AColosseumDesktopWater>& W : GWedges)
	{
		AColosseumDesktopWater* D = W.Get();
		if (!D || !D->Live || D->GetWorld() != World || !D->bLevelShown) continue;
		Max = FMath::Max(Max, D->MaxLive);
		double Facing = -2.0;
		const bool bSeen = !D->bSeenGate || World->GetTimeSeconds() - D->LastInView <= D->UnseenPause;
		if (!D->WantLive(Eye, &Facing) || !bSeen)
		{
			D->PickScore = -10.f;
			continue;
		}
		const double Bonus = D->bPicked && D->LiveState != ELive::Off ? 0.04 : 0.0;
		D->PickScore = float((bFacing ? Facing : D->Centre(Camera)) + Bonus);
		Want.Add(D);
	}
	Want.Sort([](const AColosseumDesktopWater& A, const AColosseumDesktopWater& B) { return A.PickScore > B.PickScore; });
	for (int32 i = 0; i < Want.Num(); ++i)
	{
		Want[i]->bPicked = Max <= 0 || i < Max;
	}
	for (const TWeakObjectPtr<AColosseumDesktopWater>& W : GWedges)
	{
		if (W.IsValid() && W->PickScore <= -10.f) W->bPicked = false;
	}
}

void AColosseumDesktopWater::UpdateTurns(float DeltaSeconds)
{
	// once a frame for all wedges: with SimHz, the running live falls take turns (see SimHz)
	static uint64 Done = 0;
	static float Smooth = 1.f / 60.f;
	static int32 Groups = 1;
	static double Since = 0.0;
	if (Done == GFrameCounter) return;
	Done = GFrameCounter;
	Smooth += (FMath::Clamp(DeltaSeconds, 0.001f, 0.25f) - Smooth) * 0.1f;
	const int32 Want = SimHz > 0.f ? FMath::Clamp(FMath::RoundToInt(1.f / (Smooth * SimHz)), 1, 4) : 1;
	// a change of the number of groups waits half a second, so a frame-rate wobble near a step does not toggle it
	Since = Want == Groups ? 0.0 : Since + DeltaSeconds;
	if (Since > 0.5)
	{
		Groups = Want;
		Since = 0.0;
	}
	int32 Index = 0;
	for (const TWeakObjectPtr<AColosseumDesktopWater>& W : GWedges)
	{
		AColosseumDesktopWater* D = W.Get();
		if (!D || !D->Live || D->GetWorld() != GetWorld()) continue;
		const bool bRunning = D->LiveState != ELive::Off && D->Live->IsActive() && !D->bUnseenPaused;
		if (!bRunning)
		{
			D->bTurnPaused = false;
			continue;
		}
		D->bTurnPaused = Groups > 1 && int32(GFrameCounter % uint64(Groups)) != Index % Groups;
		D->Live->SetCustomTimeDilation(float(Groups));
		D->ApplyPause();
		++Index;
	}
}

bool AColosseumDesktopWater::Selected(const FVector& Eye, double Facing) const
{
	// with MaxLive, a wanting wedge is live only if PickLive picked it (nearest the view's middle)
	if (MaxLive > 0) return bPicked;
	return true;
}

void AColosseumDesktopWater::SetHold(float Value)
{
	Hold = FMath::Clamp(Value, 0.f, 1.f);
	for (UMaterialInstanceDynamic* Mid : HoldMaterials)
	{
		if (Mid) Mid->SetScalarParameterValue(FName(TEXT("Hold")), Hold);
	}
}

bool AColosseumDesktopWater::InView(const APlayerCameraManager* Camera) const
{
	// the wedge's fall in the camera's view frustum (last frame's camera; the frustum test is exact on the game thread,
	// where a render time read back from the renderer lags by frames and flickers at low frame rates). The box in the
	// wedge's space: along the drip edge, from just inside the drum's face out past where the water lands, pool to lip
	FMatrix View, Projection, ViewProjection;
	UGameplayStatics::GetViewProjectionMatrix(Camera->GetCameraCacheView(), View, Projection, ViewProjection);
	FConvexVolume Frustum;
	GetViewFrustumBounds(Frustum, ViewProjection, false);
	const FBox Box = FBox(FVector(-130.0, -120.0, -30.0), FVector(130.0, 170.0, 460.0)).TransformBy(GetActorTransform());
	return Frustum.IntersectBox(Box.GetCenter(), Box.GetExtent() + FVector(ViewMargin));
}

#if WITH_EDITOR
namespace
{
	template<typename T> T& Field(const UStruct* Struct, void* Container, const TCHAR* Name)
	{
		const FProperty* P = Struct->FindPropertyByName(FName(Name));
		check(P);
		return *P->ContainerPtrToValuePtr<T>(Container);
	}

	// an octahedral normal in 7+7 bits, coded as a half float's bit pattern with an exponent of 1..16 (never zero, a
	// denormal, infinite or not a number), so the texture keeps it exactly; M_FlipWaterVAT decodes it with f32tof16
	FFloat16 PackNormal(FVector3f N)
	{
		N /= FMath::Max(KINDA_SMALL_NUMBER, FMath::Abs(N.X) + FMath::Abs(N.Y) + FMath::Abs(N.Z));
		FVector2f O(N.X, N.Y);
		if (N.Z < 0.f)
		{
			O = FVector2f((1.f - FMath::Abs(N.Y)) * (N.X >= 0.f ? 1.f : -1.f), (1.f - FMath::Abs(N.X)) * (N.Y >= 0.f ? 1.f : -1.f));
		}
		const uint32 OX = uint32(FMath::Clamp(FMath::RoundToInt((O.X * 0.5f + 0.5f) * 127.f), 0, 127));
		const uint32 OY = uint32(FMath::Clamp(FMath::RoundToInt((O.Y * 0.5f + 0.5f) * 127.f), 0, 127));
		const uint32 Code = OX * 128u + OY;
		FFloat16 H;
		H.Encoded = uint16(((Code / 1024u + 1u) << 10) | (Code % 1024u));
		return H;
	}
}
#endif

void AColosseumDesktopWater::UpdateRecord(float DeltaSeconds)
{
	// -FountainRecord=<package of the slot mesh, e.g. /Game/Fountain/Live/SM_FlipFallVAT> [-FountainRecordWarm=<s>]
	// [-FountainRecordFrames=<n>] [-FountainRecordStep=<s>] [-FountainRecordEvery=<k>]: let the recording system run
	// (in game time) until the fall is full and steady, then advance it k steps of the given length at a time (default
	// 2 x 1/60 s: 30 frames a second) and keep each frame's surface (the dynamic mesh the fall draws, read back through a
	// one-frame Niagara simulation cache), then write the vertex-animation texture (T_<name>; M_FlipWaterVAT takes it as its default)
	// and a note for the slot mesh (BuildReplayMesh, from a commandlet). Editor builds only.
	RecordClock += DeltaSeconds;
	float Warm = 8.f, Step = 1.f / 60.f;
	int32 Frames = 75, Every = 2;
	FParse::Value(FCommandLine::Get(), TEXT("FountainRecordWarm="), Warm);
	FParse::Value(FCommandLine::Get(), TEXT("FountainRecordFrames="), Frames);
	FParse::Value(FCommandLine::Get(), TEXT("FountainRecordStep="), Step);
	FParse::Value(FCommandLine::Get(), TEXT("FountainRecordEvery="), Every);
	if (RecordClock < Warm) return;
#if WITH_EDITOR
	const double T0 = FPlatformTime::Seconds();
	Frames = FMath::Clamp(Frames, 4, 900);
	Every = FMath::Max(Every, 1);
	UClass* StorageClass = FindObject<UClass>(nullptr, TEXT("/Script/Niagara.NiagaraDataInterfaceDynamicMeshSimCacheData"));
	FNiagaraSimCacheCreateParameters Create;
	Create.AttributeCaptureMode = ENiagaraSimCacheAttributeCaptureMode::RenderingOnly;
	Create.bAllowRebasing = false;
	Create.bAllowDataInterfaceCaching = true;
	const FTransform ToLocal = Recorder->GetComponentTransform();
	TArray<TArray<FFloat16Color>> Corners;
	Corners.SetNum(Frames);
	int32 MaxCorners = 0, bWorld = -1, bSigned = -1, Missing = 0, CapTriangles = 0, Capped = 0;
	FBox3f Box(ForceInit);
	for (int32 f = 0; f < Frames && StorageClass; ++f)
	{
		Recorder->AdvanceSimulation(Every, Step);
		UNiagaraSimCache* One = NewObject<UNiagaraSimCache>(GetTransientPackage());
		One->BeginWrite(Create, Recorder);
		One->WriteFrame(Recorder);
		One->EndWrite();
		FlushRenderingCommands();
		TArray<UObject*> Objects;
		GetObjectsWithOuter(One, Objects, EGetObjectsFlags::IncludeNestedObjects);
		UObject* Storage = nullptr;
		for (UObject* O : Objects) if (O->IsA(StorageClass)) { Storage = O; break; }
		if (!Storage) { ++Missing; One->MarkAsGarbage(); continue; }
		FArrayProperty* FramesProp = CastField<FArrayProperty>(StorageClass->FindPropertyByName(TEXT("UniqueFrames")));
		const TArray<int>& GpuIdx = *CastField<FArrayProperty>(StorageClass->FindPropertyByName(TEXT("GpuFrameIndices")))->ContainerPtrToValuePtr<TArray<int>>(Storage);
		const TArray<int>& CpuIdx = *CastField<FArrayProperty>(StorageClass->FindPropertyByName(TEXT("CpuFrameIndices")))->ContainerPtrToValuePtr<TArray<int>>(Storage);
		const UScriptStruct* FS = CastField<FStructProperty>(FramesProp->Inner)->Struct;
		FArrayProperty* SectionsProp = CastField<FArrayProperty>(FS->FindPropertyByName(TEXT("Sections")));
		const UScriptStruct* SS = CastField<FStructProperty>(SectionsProp->Inner)->Struct;
		FScriptArrayHelper Unique(FramesProp, FramesProp->ContainerPtrToValuePtr<void>(Storage));
		const int32 Index = GpuIdx.Num() > 0 && GpuIdx[0] >= 0 ? GpuIdx[0] : (CpuIdx.Num() > 0 ? CpuIdx[0] : INDEX_NONE);
		if (!Unique.IsValidIndex(Index)) { ++Missing; One->MarkAsGarbage(); continue; }
		void* Frame = Unique.GetRawPtr(Index);
		const uint32 NV = Field<uint32>(FS, Frame, TEXT("NumVertices"));
		const uint32 PosOff = Field<uint32>(FS, Frame, TEXT("PositionOffset"));
		const uint32 TanOff = Field<uint32>(FS, Frame, TEXT("TangentBasisOffset"));
		const TArray<uint8>& IndexData = Field<TArray<uint8>>(FS, Frame, TEXT("IndexData"));
		const TArray<uint8>& VertexData = Field<TArray<uint8>>(FS, Frame, TEXT("VertexData"));
		const uint32* Idx = reinterpret_cast<const uint32*>(IndexData.GetData());
		const uint32 NIdx = IndexData.Num() / 4;
		if (uint64(PosOff) + 12ull * NV > uint64(VertexData.Num()) || TanOff == uint32(INDEX_NONE) || uint64(TanOff) + 8ull * NV > uint64(VertexData.Num()))
		{
			++Missing; One->MarkAsGarbage(); continue;
		}
		const FVector3f* Pos = reinterpret_cast<const FVector3f*>(VertexData.GetData() + PosOff);
		const uint32* Tan = reinterpret_cast<const uint32*>(VertexData.GetData() + TanOff);
		auto Normal = [Tan](uint32 v, bool bAsSigned)
		{
			const uint32 Z = Tan[2 * v + 1];
			if (bAsSigned)
			{
				return FVector3f(int8(Z & 0xff), int8((Z >> 8) & 0xff), int8((Z >> 16) & 0xff)) / 127.f;
			}
			return FVector3f(float(Z & 0xff), float((Z >> 8) & 0xff), float((Z >> 16) & 0xff)) / 127.5f - FVector3f(1.f);
		};
		FScriptArrayHelper Sections(SectionsProp, SectionsProp->ContainerPtrToValuePtr<void>(Frame));
		TArray<FFloat16Color>& Out = Corners[f];
		for (int32 sct = 0; sct < Sections.Num(); ++sct)
		{
			void* Sec = Sections.GetRawPtr(sct);
			const uint32 Off = Field<uint32>(SS, Sec, TEXT("TriangleOffset"));
			const uint32 Max = Field<uint32>(SS, Sec, TEXT("MaxTriangles"));
			const uint32 Alloc = FMath::Min(Field<uint32>(SS, Sec, TEXT("AllocatedTriangles")), Max);
			CapTriangles = FMath::Max(CapTriangles, int32(Max));
			Capped += Field<uint32>(SS, Sec, TEXT("AllocatedTriangles")) >= Max ? 1 : 0;   // the surface ran out of room
			if (bWorld < 0 && Alloc > 0 && 3 * Off + 2 < NIdx && Idx[3 * Off] < NV)
			{
				// the mesh in world space or in the system's: whichever puts the first corner nearer the recorder
				const FVector P(Pos[Idx[3 * Off]]);
				bWorld = FVector::Dist(P, ToLocal.GetLocation()) < FVector::Dist(P, FVector::ZeroVector) ? 1 : 0;
				// the normals' bytes as signed or as offset: whichever gives unit lengths
				double ES = 0.0, EU = 0.0;
				for (uint32 t = Off; t < Off + FMath::Min(Alloc, 200u) && 3 * t < NIdx; ++t)
				{
					const uint32 v = Idx[3 * t];
					if (v >= NV) continue;
					ES += FMath::Abs(Normal(v, true).Size() - 1.f);
					EU += FMath::Abs(Normal(v, false).Size() - 1.f);
				}
				bSigned = ES <= EU ? 1 : 0;
				UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain record: mesh in %s space, normals %s (error %.3f against %.3f)"),
					bWorld ? TEXT("world") : TEXT("system"), bSigned ? TEXT("signed") : TEXT("offset"), ES, EU);
			}
			for (uint32 t = Off; t < Off + Alloc && 3 * t + 2 < NIdx; ++t)
			{
				for (int32 k = 0; k < 3; ++k)
				{
					const uint32 v = Idx[3 * t + k];
					FVector3f P = v < NV ? Pos[v] : FVector3f::ZeroVector;
					FVector3f N = v < NV ? Normal(v, bSigned == 1) : FVector3f::UpVector;
					if (bWorld == 1)
					{
						P = FVector3f(ToLocal.InverseTransformPosition(FVector(P)));
						N = FVector3f(ToLocal.InverseTransformVectorNoScale(FVector(N)));
					}
					Box += P;
					FFloat16Color C;
					C.R = FFloat16(P.X); C.G = FFloat16(P.Y); C.B = FFloat16(P.Z);
					C.A = PackNormal(N);
					Out.Add(C);
				}
			}
		}
		MaxCorners = FMath::Max(MaxCorners, Out.Num());
		One->MarkAsGarbage();
		if (f % 8 == 7) CollectGarbage(GARBAGE_COLLECTION_KEEPFLAGS);
	}
	// the loop: of all the frames recorded, the stretch [S, S + Loop) whose end matches its start best (the water's
	// occupancy of a coarse grid, over a few frames either side, so the motion matches too), with Pre frames before it:
	// the replay fades these in over the loop's last Pre frames, and they run straight on into its first frame
	int32 Pre = 24, LoopMin = 105, LoopMax = 135;
	FParse::Value(FCommandLine::Get(), TEXT("FountainRecordPre="), Pre);
	FParse::Value(FCommandLine::Get(), TEXT("FountainRecordLoopMin="), LoopMin);
	FParse::Value(FCommandLine::Get(), TEXT("FountainRecordLoopMax="), LoopMax);
	if (Missing == 0 && Box.IsValid && Frames >= Pre + LoopMin + 3)
	{
		constexpr int32 GX = 12, GY = 40, GZ = 90;
		const FVector3f Size = Box.GetSize() + FVector3f(1.f);
		TArray<TArray<float>> Occ;
		Occ.SetNum(Frames);
		for (int32 f = 0; f < Frames; ++f)
		{
			Occ[f].SetNumZeroed(GX * GY * GZ);
			for (const FFloat16Color& C : Corners[f])
			{
				const FVector3f P = (FVector3f(C.R.GetFloat(), C.G.GetFloat(), C.B.GetFloat()) - Box.Min) / Size;
				const int32 X = FMath::Clamp(int32(P.X * GX), 0, GX - 1), Y = FMath::Clamp(int32(P.Y * GY), 0, GY - 1), Z = FMath::Clamp(int32(P.Z * GZ), 0, GZ - 1);
				Occ[f][(Z * GY + Y) * GX + X] += 1.f;
			}
		}
		auto Diff = [&Occ](int32 A, int32 B)
		{
			double D = 0.0, T = 0.0;
			for (int32 i = 0; i < Occ[A].Num(); ++i) { D += FMath::Abs(Occ[A][i] - Occ[B][i]); T += Occ[A][i] + Occ[B][i]; }
			return T > 0.0 ? D / T : 1.0;
		};
		double Best = 1e9;
		int32 BestS = Pre, BestL = FMath::Min(LoopMax, Frames - Pre - 2);
		for (int32 L = LoopMin; L <= LoopMax; ++L)
		{
			for (int32 S0 = Pre + 2; S0 + L + 2 < Frames; ++S0)
			{
				double C = 0.0;
				for (int32 j = -2; j <= 2; ++j) C += Diff(S0 + j, S0 + L + j);
				if (C < Best) { Best = C; BestS = S0; BestL = L; }
			}
		}
		UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain record: loop frames %d..%d (%d, %.2f s) after %d frames in, mismatch %.3f (frame to next frame: %.3f)"),
			BestS, BestS + BestL, BestL, BestL / 30.0, Pre, Best / 5.0, Diff(BestS, BestS + 1));
		TArray<TArray<FFloat16Color>> Kept;
		MaxCorners = 0;
		for (int32 f = BestS - Pre; f < BestS + BestL; ++f)
		{
			MaxCorners = FMath::Max(MaxCorners, Corners[f].Num());
			Kept.Add(MoveTemp(Corners[f]));
		}
		Corners = MoveTemp(Kept);
		Frames = Corners.Num();
	}
	// a multiple of 3, so a slot's corners share a row; wider when the frames would not fit 16384 rows
	int32 Width = 6144;
	if (FMath::DivideAndRoundUp(MaxCorners, Width) * Frames > 16384)
	{
		const int32 RowsMax = FMath::Max(1, 16384 / Frames);
		Width = FMath::Min(16383, FMath::DivideAndRoundUp(FMath::DivideAndRoundUp(MaxCorners, RowsMax), 3) * 3);
	}
	const int32 Rows = FMath::Max(1, FMath::DivideAndRoundUp(MaxCorners, Width));
	const int32 Slots = Rows * Width / 3;
	const int32 Height = Rows * Frames;
	UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain record: %d frames (%d without a mesh, %d at the mesh's cap of %d triangles), at most %d triangles, %d rows a frame, texture %dx%d (%.1f MB), local box %s, %.1f s"),
		Frames, Missing, Capped, CapTriangles, MaxCorners / 3, Rows, Width, Height, Width * double(Height) * 8.0 / 1048576.0, *Box.ToString(), FPlatformTime::Seconds() - T0);
	if (Missing == 0 && MaxCorners > 0 && Height <= 16384)
	{
		const FString Dir = FPackageName::GetLongPackagePath(RecordPath);
		FString Short = FPackageName::GetShortName(RecordPath);
		Short.RemoveFromStart(TEXT("SM_"));
		auto Save = [](UObject* Asset)
		{
			UPackage* Package = Asset->GetPackage();
			Package->MarkPackageDirty();
			const FString File = FPackageName::LongPackageNameToFilename(Package->GetName(), FPackageName::GetAssetPackageExtension());
			FSavePackageArgs Args;
			Args.TopLevelFlags = RF_Public | RF_Standalone;
			Args.SaveFlags = SAVE_NoError;
			const bool bSaved = UPackage::SavePackage(Package, Asset, *File, Args);
			UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain record: saved %d %s, %.1f MB"), bSaved, *File, IFileManager::Get().FileSize(*File) / 1048576.0);
			return bSaved;
		};
		// the texture: frame f's corners from row f x Rows; unused slots collapse to a point (nothing drawn)
		TArray<FFloat16Color> Texels;
		FFloat16Color Empty;
		Empty.R = Empty.G = Empty.B = FFloat16(0.f);
		Empty.A = PackNormal(FVector3f::UpVector);
		Texels.Init(Empty, Width * Height);
		for (int32 f = 0; f < Frames; ++f)
		{
			FMemory::Memcpy(Texels.GetData() + int64(f) * Rows * Width, Corners[f].GetData(), Corners[f].Num() * sizeof(FFloat16Color));
		}
		Corners.Empty();
		const FString TexName = TEXT("T_") + Short;
		UTexture2D* Tex = NewObject<UTexture2D>(CreatePackage(*(Dir / TexName)), FName(*TexName), RF_Public | RF_Standalone);
		Tex->Source.Init(Width, Height, 1, 1, TSF_RGBA16F, reinterpret_cast<const uint8*>(Texels.GetData()));
		Texels.Empty();
		Tex->CompressionSettings = TC_HDR;
		Tex->CompressionNone = true;
		Tex->SRGB = false;
		Tex->MipGenSettings = TMGS_NoMipmaps;
		Tex->LODGroup = TEXTUREGROUP_16BitData;
		Tex->Filter = TF_Nearest;
		Tex->NeverStream = true;
		Tex->AddressX = TA_Clamp;
		Tex->AddressY = TA_Clamp;
		Tex->PostEditChange();
		Save(Tex);
		// the slot mesh is built by a commandlet (BuildReplayMesh: the mesh build wants the editor), from this note
		const FString Note = FPaths::ProjectSavedDir() / TEXT("fountain_vat.json");
		FFileHelper::SaveStringToFile(FString::Printf(TEXT("{\"mesh\": \"%s\", \"texture\": \"%s\", \"slots\": %d, \"width\": %d, \"rows\": %d, \"frames\": %d, \"pre\": %d, \"min\": [%.2f, %.2f, %.2f], \"max\": [%.2f, %.2f, %.2f]}\n"),
			*RecordPath, *(Dir / TexName), Slots, Width, Rows, Frames, Pre, Box.Min.X, Box.Min.Y, Box.Min.Z, Box.Max.X, Box.Max.Y, Box.Max.Z), *Note);
		UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain record: slot mesh to build from %s"), *Note);
	}
	UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain record: done in %.1f s"), FPlatformTime::Seconds() - T0);
#else
	UE_LOG(LogTemp, Error, TEXT("[colosseum] fountain record: needs an editor build"));
#endif
	Recorder->DeactivateImmediate();
	Recorder->DestroyComponent();
	Recorder = nullptr;
}

bool AColosseumDesktopWater::BuildRingMesh(const FString& Path, UMaterialInterface* Material, float Inner, float Outer, int32 Rings, int32 Segments, float Rin, float Rout)
{
	// the pool's surface where the sheets strike it, dense enough to be moved (M_FountainWater's displacement, fount37):
	// a flat ring round the axis, Inner..Outer metres out, laid out as the pool's own surface is (UV0: metres east and
	// north of the axis, Blender's axes; UV1: the pool's inner and outer radius), so the material draws it as the pool
#if WITH_EDITOR
	if (Rings < 1 || Segments < 3 || Outer <= Inner) return false;
	const FString Name = FPackageName::GetShortName(Path);
	UStaticMesh* Mesh = NewObject<UStaticMesh>(CreatePackage(*Path), FName(*Name), RF_Public | RF_Standalone);
	FMeshDescription Desc;
	FStaticMeshAttributes Attributes(Desc);
	Attributes.Register();
	const FPolygonGroupID Group = Desc.CreatePolygonGroup();
	Attributes.GetPolygonGroupMaterialSlotNames()[Group] = FName(TEXT("Water"));
	TVertexAttributesRef<FVector3f> Positions = Attributes.GetVertexPositions();
	TVertexInstanceAttributesRef<FVector2f> UVs = Attributes.GetVertexInstanceUVs();
	UVs.SetNumChannels(2);
	TVertexInstanceAttributesRef<FVector3f> Normals = Attributes.GetVertexInstanceNormals();
	TVertexInstanceAttributesRef<FVector3f> Tangents = Attributes.GetVertexInstanceTangents();
	TVertexInstanceAttributesRef<float> Signs = Attributes.GetVertexInstanceBinormalSigns();
	TArray<FVertexInstanceID> Inst;
	Inst.SetNum((Rings + 1) * (Segments + 1));
	for (int32 i = 0; i <= Rings; ++i)
	{
		// rows closer together near the inner edge, where the surface moves most
		const float u = float(i) / Rings, r = Inner + (Outer - Inner) * u * u * 0.5f + (Outer - Inner) * u * 0.5f;
		for (int32 j = 0; j <= Segments; ++j)
		{
			const float a = 2.f * PI * j / Segments;
			const float bx = r * FMath::Cos(a), by = r * FMath::Sin(a);
			const FVertexID V = Desc.CreateVertex();
			Positions[V] = FVector3f(bx * 100.f, -by * 100.f, 0.f);   // Blender's y is Unreal's -y
			const FVertexInstanceID I = Desc.CreateVertexInstance(V);
			UVs.Set(I, 0, FVector2f(bx, by));
			UVs.Set(I, 1, FVector2f(Rin, Rout));
			Normals[I] = FVector3f::UpVector;
			Tangents[I] = FVector3f::ForwardVector;
			Signs[I] = 1.f;
			Inst[i * (Segments + 1) + j] = I;
		}
	}
	for (int32 i = 0; i < Rings; ++i)
	{
		for (int32 j = 0; j < Segments; ++j)
		{
			const FVertexInstanceID A = Inst[i * (Segments + 1) + j], B = Inst[i * (Segments + 1) + j + 1];
			const FVertexInstanceID C = Inst[(i + 1) * (Segments + 1) + j], D = Inst[(i + 1) * (Segments + 1) + j + 1];
			Desc.CreateTriangle(Group, TArray<FVertexInstanceID>{A, C, B});   // up, with Unreal's y flipped
			Desc.CreateTriangle(Group, TArray<FVertexInstanceID>{B, C, D});
		}
	}
	FStaticMeshSourceModel& Source = Mesh->AddSourceModel();
	Source.BuildSettings.bRecomputeNormals = false;
	Source.BuildSettings.bRecomputeTangents = false;
	Source.BuildSettings.bUseFullPrecisionUVs = true;
	Source.BuildSettings.bGenerateLightmapUVs = false;
	Source.BuildSettings.DistanceFieldResolutionScale = 0.f;
	Mesh->CreateMeshDescription(0, MoveTemp(Desc));
	Mesh->CommitMeshDescription(0);
	Mesh->GetStaticMaterials().Add(FStaticMaterial(Material, FName(TEXT("Water")), FName(TEXT("Water"))));
	Mesh->GetNaniteSettings().bEnabled = false;
	Mesh->bGenerateMeshDistanceField = false;
	Mesh->SetPositiveBoundsExtension(FVector(0.0, 0.0, 30.0));
	Mesh->SetNegativeBoundsExtension(FVector(0.0, 0.0, 10.0));
	Mesh->Build(true);
	Mesh->PostEditChange();
	Mesh->MarkPackageDirty();
	const FString File = FPackageName::LongPackageNameToFilename(Path, FPackageName::GetAssetPackageExtension());
	FSavePackageArgs Args;
	Args.TopLevelFlags = RF_Public | RF_Standalone;
	Args.SaveFlags = SAVE_NoError;
	const bool bSaved = UPackage::SavePackage(Mesh->GetPackage(), Mesh, *File, Args);
	UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain ring mesh: %s, %d triangles, saved %d"), *Path, 2 * Rings * Segments, bSaved);
	return bSaved;
#else
	return false;
#endif
}

bool AColosseumDesktopWater::BuildReplayMesh(const FString& Path, UMaterialInterface* Material, int32 Slots, int32 Width, FVector BoxMin, FVector BoxMax)
{
	// the replay's slot mesh: UV0 = (column, row within a frame) of each corner's texel in the recording's texture; at
	// rest each slot is a small triangle (M_FlipWaterVAT subtracts the same), never welded or dropped
#if WITH_EDITOR
	if (Slots <= 0 || Width <= 0 || Width % 3 != 0) return false;
	const FString Name = FPackageName::GetShortName(Path);
	UStaticMesh* Mesh = NewObject<UStaticMesh>(CreatePackage(*Path), FName(*Name), RF_Public | RF_Standalone);
	FMeshDescription Desc;
	FStaticMeshAttributes Attributes(Desc);
	Attributes.Register();
	Desc.ReserveNewVertices(3 * Slots);
	Desc.ReserveNewVertexInstances(3 * Slots);
	Desc.ReserveNewTriangles(Slots);
	const FPolygonGroupID Group = Desc.CreatePolygonGroup();
	Attributes.GetPolygonGroupMaterialSlotNames()[Group] = FName(TEXT("Water"));
	TVertexAttributesRef<FVector3f> Positions = Attributes.GetVertexPositions();
	TVertexInstanceAttributesRef<FVector2f> UVs = Attributes.GetVertexInstanceUVs();
	UVs.SetNumChannels(1);
	TVertexInstanceAttributesRef<FVector3f> Normals = Attributes.GetVertexInstanceNormals();
	TVertexInstanceAttributesRef<FVector3f> Tangents = Attributes.GetVertexInstanceTangents();
	TVertexInstanceAttributesRef<float> Signs = Attributes.GetVertexInstanceBinormalSigns();
	TArray<FVertexInstanceID> Corner;
	Corner.SetNumUninitialized(3);
	for (int32 sl = 0; sl < Slots; ++sl)
	{
		for (int32 k = 0; k < 3; ++k)
		{
			const int32 c = 3 * sl + k;
			const float Col = float(c % Width), Row = float(c / Width);
			const FVertexID V = Desc.CreateVertex();
			Positions[V] = FVector3f(Col * 0.01f, Row * 0.01f, k == 1 ? 0.01f : 0.f);
			const FVertexInstanceID I = Desc.CreateVertexInstance(V);
			UVs.Set(I, 0, FVector2f(Col, Row));
			Normals[I] = FVector3f::UpVector;
			Tangents[I] = FVector3f::ForwardVector;
			Signs[I] = 1.f;
			Corner[k] = I;
		}
		Desc.CreateTriangle(Group, Corner);
	}
	FStaticMeshSourceModel& Source = Mesh->AddSourceModel();
	Source.BuildSettings.bRecomputeNormals = false;
	Source.BuildSettings.bRecomputeTangents = false;
	Source.BuildSettings.bRemoveDegenerates = false;
	Source.BuildSettings.bUseFullPrecisionUVs = true;
	Source.BuildSettings.bGenerateLightmapUVs = false;
	Source.BuildSettings.bBuildReversedIndexBuffer = false;
	Source.BuildSettings.DistanceFieldResolutionScale = 0.f;
	Mesh->CreateMeshDescription(0, MoveTemp(Desc));
	Mesh->CommitMeshDescription(0);
	Mesh->GetStaticMaterials().Add(FStaticMaterial(Material, FName(TEXT("Water")), FName(TEXT("Water"))));
	Mesh->GetNaniteSettings().bEnabled = false;
	Mesh->bGenerateMeshDistanceField = false;
	Mesh->SetLightMapCoordinateIndex(0);
	Mesh->SetNegativeBoundsExtension(FVector(FMath::Max(0.0, -BoxMin.X), FMath::Max(0.0, -BoxMin.Y), FMath::Max(0.0, -BoxMin.Z)) + FVector(20.0));
	Mesh->SetPositiveBoundsExtension(FVector(FMath::Max(0.0, BoxMax.X), FMath::Max(0.0, BoxMax.Y), FMath::Max(0.0, BoxMax.Z)) + FVector(20.0));
	Mesh->Build(true);
	Mesh->PostEditChange();
	Mesh->MarkPackageDirty();
	const FString File = FPackageName::LongPackageNameToFilename(Path, FPackageName::GetAssetPackageExtension());
	FSavePackageArgs Args;
	Args.TopLevelFlags = RF_Public | RF_Standalone;
	Args.SaveFlags = SAVE_NoError;
	const bool bSaved = UPackage::SavePackage(Mesh->GetPackage(), Mesh, *File, Args);
	UE_LOG(LogTemp, Display, TEXT("[colosseum] fountain replay mesh: %s, %d slots, saved %d, %.1f MB"), *Path, Slots, bSaved, IFileManager::Get().FileSize(*File) / 1048576.0);
	return bSaved;
#else
	return false;
#endif
}

void AColosseumDesktopWater::UpdateSplash()
{
	// the splash runs while the camera is within SplashDistance of the axis and the pool's ring (where the falls land)
	// is in view, with half a second's grace; its emitters are stateless, so stopping and starting them costs nothing
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (!PC || !PC->PlayerCameraManager) return;
	const APlayerCameraManager* Camera = PC->PlayerCameraManager;
	if (!Splashes[0]) return;
	const FVector Axis = Splashes[0]->GetComponentLocation();
	const double Now = GetWorld()->GetTimeSeconds();
	bool bWant = FVector::DistSquared(Camera->GetCameraLocation(), Axis) < double(SplashDistance) * SplashDistance;
	if (bWant)
	{
		FMatrix View, Projection, ViewProjection;
		UGameplayStatics::GetViewProjectionMatrix(Camera->GetCameraCacheView(), View, Projection, ViewProjection);
		FConvexVolume Frustum;
		GetViewFrustumBounds(Frustum, ViewProjection, false);
		if (Frustum.IntersectBox(Axis + FVector(0.0, 0.0, 60.0), FVector(600.0, 600.0, 90.0)))
		{
			LastSplashSeen = Now;
		}
		bWant = Now - LastSplashSeen < 0.5;
	}
	if (bWant == bSplashOn) return;
	bSplashOn = bWant;
	for (UNiagaraComponent* S : Splashes)
	{
		if (!S) continue;
		if (bWant) S->Activate(true); else S->Deactivate();
	}
	Note(bWant ? TEXT("splash on") : TEXT("splash off"));
}

void AColosseumDesktopWater::PauseLive(bool bPause)
{
	// out of view (UnseenPause); the live system is also paused while not its turn (SimHz) or parked
	if (bUnseenPaused != bPause)
	{
		bUnseenPaused = bPause;
		Note(bPause ? TEXT("paused (not seen)") : TEXT("resumed"));
	}
	ApplyPause();
}

void AColosseumDesktopWater::ApplyPause()
{
	if (!Live) return;
	const bool bPause = LiveState != ELive::Off && (bUnseenPaused || bTurnPaused || LiveState == ELive::Parked);
	if (bPause == bLivePaused) return;
	bLivePaused = bPause;
	Live->SetPaused(bPause);
}

void AColosseumDesktopWater::UpdateLive(float DeltaSeconds)
{
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (!PC || !PC->PlayerCameraManager) return;
	if (LiveState != ELive::Off && !Live->IsActive())
	{
		// stopped from outside (the level hidden by the switch to today unregisters it): start over, the cache drawn
		LiveState = ELive::Off;
		bLivePaused = false;
		bUnseenPaused = false;
		SetHold(1.f);
		Note(TEXT("stopped outside"));
	}
	const FVector Eye = PC->PlayerCameraManager->GetCameraLocation();
	// what is not on screen costs nothing: a live fall out of sight is paused (it keeps its water and goes on from there
	// when seen again, so the view comes back to a full fall), and a wedge starts its live fall only when seen
	const double Now = GetWorld()->GetTimeSeconds();
	if (!bSeenGate || InView(PC->PlayerCameraManager))
	{
		LastInView = Now;
	}
	const bool bSeen = Now - LastInView <= UnseenPause;
	if (MaxLive > 0) PickLive(PC->PlayerCameraManager, GetWorld());
	double Facing = 0.0;
	const bool bNear = WantLive(Eye, &Facing);
	const bool bWant = bNear && Selected(Eye, Facing);
	PauseLive(LiveState != ELive::Off && !bSeen);
	switch (LiveState)
	{
	case ELive::Off:
		if (bWant && bSeen)
		{
			Live->Activate(true);
			Live->SetVisibility(true);
			bLivePaused = false;
			LiveState = ELive::Filling;
			LiveClock = 0.f;
			Note(TEXT("fill"));
		}
		break;
	case ELive::Filling:
		if (!bWant)
		{
			Live->DeactivateImmediate();
			bLivePaused = false;
			bUnseenPaused = false;
			LiveState = ELive::Off;
			Note(TEXT("off (not full)"));
		}
		else if (bSeen && (LiveClock += DeltaSeconds) >= FillTime)
		{
			LiveState = ELive::On;
			Note(TEXT("full"));
		}
		break;
	case ELive::On:
		if (!bWant)
		{
			LiveState = ELive::Leaving;
			CacheCheck = 1.f;   // the cache shows again as the hold rises: let it play from the next frame
			Note(TEXT("leave"));
		}
		break;
	case ELive::Leaving:
		if (bWant)
		{
			LiveState = ELive::On;
			Note(TEXT("back"));
		}
		else if (Hold >= 1.f)
		{
			if (bNear && MaxLive > 0)
			{
				// still near, only not picked (MaxLive): parked, paused and hidden, its water kept, so that when it is
				// picked again it comes back full at once
				LiveState = ELive::Parked;
				Live->SetVisibility(false);
				Note(TEXT("parked"));
			}
			else
			{
				Live->DeactivateImmediate();
				bLivePaused = false;
				bUnseenPaused = false;
				LiveState = ELive::Off;
				Note(TEXT("off"));
			}
		}
		break;
	case ELive::Parked:
		if (bWant && bSeen)
		{
			Live->SetVisibility(true);
			LiveState = ELive::On;
			Note(TEXT("unparked"));
		}
		else if (!bNear)
		{
			Live->DeactivateImmediate();
			Live->SetVisibility(true);
			bLivePaused = false;
			bUnseenPaused = false;
			LiveState = ELive::Off;
			Note(TEXT("off (parked)"));
		}
		break;
	}
	ApplyPause();
	if (SimHz > 0.f) UpdateTurns(DeltaSeconds);
	const float Target = LiveState == ELive::On ? 0.f : 1.f;
	if (Hold != Target)
	{
		SetHold(Target > Hold ? FMath::Min(Target, Hold + DeltaSeconds / FadeTime) : FMath::Max(Target, Hold - DeltaSeconds / FadeTime));
	}
	// the live fall fades out as the cache fades in when it hands over (Leaving); it is drawn in full while it fills
	// (the cache is held over it then) and once it is on
	const float HideTarget = LiveState == ELive::Leaving || LiveState == ELive::Parked ? Hold : 0.f;
	if (LiveHideIndex >= 0 && HideTarget != LiveHide)
	{
		LiveHide = HideTarget;
		Live->SetCustomPrimitiveDataFloat(LiveHideIndex, LiveHide);
	}
}
