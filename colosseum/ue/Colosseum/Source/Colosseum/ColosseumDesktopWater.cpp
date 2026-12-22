#include "ColosseumDesktopWater.h"

#include "GeometryCacheComponent.h"
#include "Engine/StaticMeshActor.h"
#include "EngineUtils.h"
#include "Components/PrimitiveComponent.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "NiagaraComponent.h"
#include "NiagaraSystem.h"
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
		if (Mesh && Mesh->GetStaticMesh() == HideMesh)
		{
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
		if (!bShown) StopLive(TEXT("hidden"));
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
	if ((bHideDone || !HideMesh) && !bWatchNear && !Live && !bFreeze && FarHz <= 0.f)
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
	bHideDone = !HideMesh || HideReplaced();
	StartLive();
	if (bFreeze || FarHz > 0.f || !bHideDone || Live || (SwitchDistance > 0.f && bDeactivateNearBeyond && NearActors.Num() > 0))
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
	const bool bHidden = bSeenGate && Live && LiveState == ELive::On && Hold <= 0.f;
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
		Note(Why);
	}
	PauseLive(false);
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
	Live = NewObject<UNiagaraComponent>(this, TEXT("Live"));
	Live->SetAutoActivate(false);
	Live->SetupAttachment(Cache);
	Live->SetRelativeLocation(LiveOffset);
	Live->SetRelativeRotation(FRotator(0.0, LiveYaw, 0.0));
	Live->SetCastShadow(false);
	Live->SetAsset(LiveSystem);
	Live->RegisterComponent();
	Live->SetVariableVec3(FName(TEXT("World Grid Extents")), LiveExtents);
	Live->SetVariableFloat(FName(TEXT("Water Height")), 0.f);
	PrimaryActorTick.TickInterval = 0.f;   // the hold fades every frame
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

bool AColosseumDesktopWater::Selected(const FVector& Eye, double Facing) const
{
	// with MaxLive, a wanting wedge is live only if fewer than MaxLive other wanting wedges face the camera more squarely
	// (live ones get a small bonus, so the choice does not flicker as the camera moves)
	if (MaxLive <= 0) return true;
	const double Mine = Facing + (LiveState == ELive::Off ? 0.0 : 0.05);
	int32 Better = 0;
	for (const TWeakObjectPtr<AColosseumDesktopWater>& W : GWedges)
	{
		const AColosseumDesktopWater* Other = W.Get();
		if (!Other || Other == this || !Other->Live || Other->GetWorld() != GetWorld() || !Other->bLevelShown) continue;
		double F = 0.0;
		if (!Other->WantLive(Eye, &F)) continue;
		F += Other->LiveState == ELive::Off ? 0.0 : 0.05;
		if (F > Mine || (F == Mine && Other < this)) ++Better;
	}
	return Better < MaxLive;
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

void AColosseumDesktopWater::PauseLive(bool bPause)
{
	if (!Live || bPause == bLivePaused) return;
	bLivePaused = bPause;
	Live->SetPaused(bPause);
	Note(bPause ? TEXT("paused (not seen)") : TEXT("resumed"));
}

void AColosseumDesktopWater::UpdateLive(float DeltaSeconds)
{
	const APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (!PC || !PC->PlayerCameraManager) return;
	if (LiveState != ELive::Off && !Live->IsActive())
	{
		// stopped from outside (the level hidden by the switch to today unregisters it): start over, the cache drawn
		LiveState = ELive::Off;
		PauseLive(false);
		SetHold(1.f);
		Note(TEXT("stopped outside"));
	}
	const FVector Eye = PC->PlayerCameraManager->GetCameraLocation();
	double Facing = 0.0;
	const bool bWant = WantLive(Eye, &Facing) && Selected(Eye, Facing);
	// what is not on screen costs nothing: a live fall out of sight is paused (it keeps its water and goes on from there
	// when seen again, so the view comes back to a full fall), and a wedge starts its live fall only when seen
	const double Now = GetWorld()->GetTimeSeconds();
	if (!bSeenGate || InView(PC->PlayerCameraManager))
	{
		LastInView = Now;
	}
	const bool bSeen = Now - LastInView <= UnseenPause;
	if (LiveState != ELive::Off)
	{
		PauseLive(!bSeen);
	}
	switch (LiveState)
	{
	case ELive::Off:
		if (bWant && bSeen)
		{
			Live->Activate(true);
			LiveState = ELive::Filling;
			LiveClock = 0.f;
			Note(TEXT("fill"));
		}
		break;
	case ELive::Filling:
		if (!bWant)
		{
			Live->DeactivateImmediate();
			PauseLive(false);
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
			Live->DeactivateImmediate();
			PauseLive(false);
			LiveState = ELive::Off;
			Note(TEXT("off"));
		}
		break;
	}
	const float Target = LiveState == ELive::On ? 0.f : 1.f;
	if (Hold != Target)
	{
		SetHold(Target > Hold ? FMath::Min(Target, Hold + DeltaSeconds / FadeTime) : FMath::Max(Target, Hold - DeltaSeconds / FadeTime));
	}
}
