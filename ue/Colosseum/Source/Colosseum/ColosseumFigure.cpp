#include "ColosseumFigure.h"

#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimSequence.h"
#include "Animation/AnimationPoseData.h"
#include "AnimationRuntime.h"
#include "Components/SkeletalMeshComponent.h"
#include "EngineUtils.h"
#include "Camera/PlayerCameraManager.h"
#include "GameFramework/GameModeBase.h"
#include "Kismet/GameplayStatics.h"

namespace
{
	constexpr float BlendIn = 0.4f;    // seconds
	constexpr float BlendOut = 0.6f;
	// Strands, skinning and the ray-tracing scene cost the frame a few milliseconds while the figures exist, seen or not:
	// they are drawn only while the box is near enough and in or near the view (a margin, so that shadows and the
	// strands' first frames are ready before they come into the picture)
	constexpr double ShowDistance = 9000.0;    // cm
	constexpr double ShowMargin = 20.0;        // degrees beyond the corner of the view
	// and the strands only while a figure stands at least this part of the picture's height (about 30 pixels of 1080)
	constexpr double StrandsHeight = 0.03;
	constexpr double FigureHeight = 200.0;     // cm

	struct FFigureProxy : public FAnimInstanceProxy
	{
		using FAnimInstanceProxy::FAnimInstanceProxy;

		virtual void PreUpdate(UAnimInstance* Instance, float DeltaSeconds) override
		{
			FAnimInstanceProxy::PreUpdate(Instance, DeltaSeconds);
			const AColosseumFigure* Figure = Cast<AColosseumFigure>(Instance->GetOwningActor());
			Idle = Figure ? Figure->Idle.Get() : nullptr;
			Salute = Figure ? Figure->Salute.Get() : nullptr;
			if (Figure)
			{
				Figure->GetPose(IdleTime, SaluteTime, Weight);
			}
		}

		virtual bool Evaluate(FPoseContext& Output) override
		{
			FAnimationPoseData Out(Output);
			if (!Idle)
			{
				Output.ResetToRefPose();
			}
			else if (!Salute || Weight <= 0.0f)
			{
				Idle->GetAnimationPose(Out, FAnimExtractContext(double(IdleTime)));
			}
			else if (Weight >= 1.0f)
			{
				Salute->GetAnimationPose(Out, FAnimExtractContext(double(SaluteTime)));
			}
			else
			{
				// bones, curves (the ArmpitFix corrective) and attributes, blended
				FPoseContext A(this), B(this);
				FAnimationPoseData AData(A), BData(B);
				Idle->GetAnimationPose(AData, FAnimExtractContext(double(IdleTime)));
				Salute->GetAnimationPose(BData, FAnimExtractContext(double(SaluteTime)));
				FAnimationRuntime::BlendTwoPosesTogether(AData, BData, 1.0f - Weight, Out);
			}
			return true;
		}

		const UAnimSequence* Idle = nullptr;
		const UAnimSequence* Salute = nullptr;
		float IdleTime = 0.0f;
		float SaluteTime = 0.0f;
		float Weight = 0.0f;
	};
}

AColosseumFigure::AColosseumFigure()
{
	PrimaryActorTick.bCanEverTick = true;
	Body = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Body"));
	RootComponent = Body;
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->AnimClass = UColosseumFigureAnim::StaticClass();     // in the default animation blueprint mode
	// shadows and bound grooms need the pose also when the figure itself is out of view
	Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
}

void AColosseumFigure::BeginPlay()
{
	Super::BeginPlay();
	// the film sets the clock in the game mode's tick: pose after it, in the same frame
	if (AGameModeBase* Mode = GetWorld()->GetAuthGameMode())
	{
		Body->AddTickPrerequisiteActor(Mode);
	}
	// In the film the body keeps its finest level of detail. When the mesh changes level its bound grooms (hair,
	// beard, brows) are not drawn for a frame, as the skin cache of the new level is not ready: Hadrian's hair and
	// beard vanished for one frame as the camera came up to the box (film 6, landscape, frame 3174 at 105.8 s). The
	// film is rendered offline, so the cost does not matter there; the game keeps the automatic levels.
	// -ColosseumFigureLOD=<n>: hold level n (1-based as the engine's forced LOD; 0 automatic), in the film or the game.
	FString FilmFile;
	int32 Forced = FParse::Value(FCommandLine::Get(), TEXT("ColosseumFilm="), FilmFile) ? 1 : 0;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumFigureLOD="), Forced);
	Body->SetForcedLOD(FMath::Max(Forced, 0));
}

void AColosseumFigure::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bFilmClock)
	{
		Clock += DeltaSeconds;
	}
	bool bShow = true;
	bool bStrands = true;
	if (const APlayerCameraManager* Camera = UGameplayStatics::GetPlayerCameraManager(this, 0))
	{
		const FMinimalViewInfo& View = Camera->GetCameraCacheView();
		const FVector ToBox = GetActorLocation() - View.Location;
		const double HalfWide = FMath::DegreesToRadians(0.5 * View.FOV);
		const double Aspect = View.AspectRatio > 0.0f ? View.AspectRatio : 16.0 / 9.0;
		const double Corner = FMath::RadiansToDegrees(FMath::Atan(FMath::Tan(HalfWide) * FMath::Sqrt(1.0 + 1.0 / (Aspect * Aspect))));
		const double Off = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(ToBox.GetSafeNormal() | View.Rotation.Vector(), -1.0, 1.0)));
		bShow = ToBox.Size() < 400.0 || (ToBox.Size() < ShowDistance && Off < Corner + ShowMargin);
		const double TanHalfHigh = FMath::Tan(HalfWide) / Aspect;
		bStrands = bShow && FigureHeight / (2.0 * FMath::Max(ToBox.Size(), 1.0) * TanHalfHigh) > StrandsHeight;
	}
	if (bShow == IsHidden())
	{
		SetActorHiddenInGame(!bShow);
	}
	TArray<AActor*> Attached;
	GetAttachedActors(Attached);
	for (AActor* A : Attached)
	{
		if (bStrands == A->IsHidden())
		{
			A->SetActorHiddenInGame(!bStrands);
		}
	}
}

void AColosseumFigure::GetPose(float& IdleTime, float& SaluteTime, float& SaluteWeight) const
{
	const double IdleLength = Idle ? FMath::Max(Idle->GetPlayLength(), 0.01) : 1.0;
	IdleTime = float(FMath::Fmod(FMath::Max(Clock + IdleOffset, 0.0), IdleLength));
	const float Length = Salute ? Salute->GetPlayLength() : 0.0f;
	const float S = float(Clock - SaluteStart);
	SaluteTime = FMath::Clamp(S, 0.0f, Length);
	const float W = (S >= 0.0f && S < Length) ? FMath::Clamp(FMath::Min(S / BlendIn, (Length - S) / BlendOut), 0.0f, 1.0f) : 0.0f;
	SaluteWeight = W * W * (3.0f - 2.0f * W);
}

void AColosseumFigure::SetClockAll(const UWorld* World, float Seconds)
{
	for (TActorIterator<AColosseumFigure> It(World); It; ++It)
	{
		It->Clock = Seconds;
		It->bFilmClock = true;
	}
}

void AColosseumFigure::SaluteAll(const UWorld* World)
{
	for (TActorIterator<AColosseumFigure> It(World); It; ++It)
	{
		if (It->Salute && It->Clock - It->SaluteStart >= It->Salute->GetPlayLength())
		{
			It->SaluteStart = It->Clock;
		}
	}
}

FAnimInstanceProxy* UColosseumFigureAnim::CreateAnimInstanceProxy()
{
	return new FFigureProxy(this);
}

void UColosseumFigureAnim::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy)
{
	delete static_cast<FFigureProxy*>(InProxy);
}
