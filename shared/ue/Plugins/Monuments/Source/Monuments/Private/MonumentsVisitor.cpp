#include "MonumentsVisitor.h"

#include "Camera/CameraComponent.h"
#include "ContentStreaming.h"
#include "Components/CapsuleComponent.h"
#include "Components/PointLightComponent.h"
#include "EngineUtils.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/Engine.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/GameUserSettings.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Monuments.h"
#include "MonumentsInvaders.h"
#include "UnrealClient.h"
#include "SceneView.h"
#include "SceneViewExtension.h"

// -<P>ViewTour and -<P>ShotsReady: the exposure the engine's eye adaptation last read back, for the game's view
// (scene captures skipped), so the readiness test can wait for it to settle. Made only in those test modes.
class FMonumentsExposureWatch : public FSceneViewExtensionBase
{
public:
	FMonumentsExposureWatch(const FAutoRegister& AutoRegister) : FSceneViewExtensionBase(AutoRegister) {}
	virtual void BeginRenderViewFamily(FSceneViewFamily& Family) override
	{
		if (Family.Views.Num() > 0 && Family.Views[0] && !Family.Views[0]->bIsSceneCapture && !Family.Views[0]->bIsReflectionCapture
			&& !Family.Views[0]->bIsPlanarReflection)
		{
			Exposure = Family.Views[0]->GetLastEyeAdaptationExposure();
		}
	}
	float Exposure = 0.0f;
};

using Monuments::FromBlender;
using Monuments::ToBlender;

namespace
{
	UInputAction* NewAction(UObject* Outer, EInputActionValueType Type)
	{
		UInputAction* Action = NewObject<UInputAction>(Outer);
		Action->ValueType = Type;
		return Action;
	}

	template <typename T>
	T* AddModifier(UObject* Outer, FEnhancedActionKeyMapping& Mapping)
	{
		T* Modifier = NewObject<T>(Outer);
		Mapping.Modifiers.Add(Modifier);
		return Modifier;
	}

	void SetCVar(const TCHAR* Name, float V)
	{
		if (IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			C->Set(V, ECVF_SetByCode);
		}
	}
}

AMonumentsVisitor::AMonumentsVisitor()
{
	PrimaryActorTick.bCanEverTick = true;

	GetCapsuleComponent()->InitCapsuleSize(30.0f, 88.0f);
	BaseEyeHeight = EyeAboveCapsuleCentre;

	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(GetCapsuleComponent());
	Camera->SetRelativeLocation(FVector(0.0, 0.0, EyeAboveCapsuleCentre));
	Camera->bUsePawnControlRotation = true;
	Camera->SetFieldOfView(90.0f);
	// less motion blur than a film, since the viewer turns the camera by hand
	FPostProcessSettings& PP = Camera->PostProcessSettings;
	PP.bOverride_MotionBlurAmount = true;
	PP.MotionBlurAmount = 0.2f;
	PP.bOverride_AutoExposureBias = true;
	PP.AutoExposureBias = 0.0f;
	Camera->PostProcessBlendWeight = 1.0f;
	Lantern = CreateDefaultSubobject<UPointLightComponent>(TEXT("Lantern"));
	Lantern->SetupAttachment(Camera);
	Lantern->SetRelativeLocation(FVector(10.0, 0.0, -25.0));
	Lantern->SetCastShadows(false);
	Lantern->SetIntensityUnits(ELightUnits::Candelas);
	Lantern->SetIntensity(0.0f);
	Lantern->SetVisibility(false);
	Lantern->bAffectsWorld = true;
	Lantern->VolumetricScatteringIntensity = 0.0f;

	bUseControllerRotationYaw = true;
	bUseControllerRotationPitch = false;
	bUseControllerRotationRoll = false;

	UCharacterMovementComponent* Move = GetCharacterMovement();
	Move->MaxStepHeight = 45.0f;
	Move->BrakingDecelerationWalking = 1200.0f;
	Move->BrakingDecelerationFlying = 1500.0f;
	Move->JumpZVelocity = 380.0f;
	Move->AirControl = 0.3f;
	ApplySpeeds();
}

void AMonumentsVisitor::BeginPlay()
{
	Super::BeginPlay();
	Camera->SetRelativeLocation(FVector(0.0, 0.0, EyeAboveCapsuleCentre));
	BaseEyeHeight = EyeAboveCapsuleCentre;
	if (bManualExposure)
	{
		FPostProcessSettings& PP = Camera->PostProcessSettings;
		PP.bOverride_AutoExposureMethod = true;
		PP.AutoExposureMethod = EAutoExposureMethod::AEM_Manual;
		PP.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
		PP.AutoExposureApplyPhysicalCameraExposure = false;
	}
	if (Viewpoints.Num() == 0)
	{
		Viewpoints.Add({TEXT("Start"), ToBlender(GetActorLocation() + FVector(0.0, 0.0, EyeAboveCapsuleCentre)),
			ToBlender(GetActorLocation() + GetActorForwardVector() * 1000.0), NAME_None, false});
	}
	ViewpointName = Viewpoints[0].Name;
	// -MonumentsCVars=<name>:<value>+<name>:<value>: console variables from the command line, in Shipping too (-DPCVars and
	// -ini: are read in Development only): the browser page's ?try= links, for finding a fault on a device out of reach
	FString CVars;
	if (FParse::Value(FCommandLine::Get(), TEXT("MonumentsCVars="), CVars, false))
	{
		TArray<FString> Pairs;
		CVars.ParseIntoArray(Pairs, TEXT("+"));
		for (const FString& Pair : Pairs)
		{
			FString Name, Value;
			IConsoleVariable* Var = Pair.Split(TEXT(":"), &Name, &Value) ? IConsoleManager::Get().FindConsoleVariable(*Name) : nullptr;
			if (Var)
			{
				Var->Set(*Value, ECVF_SetByConsole);
			}
			UE_LOG(LogMonuments, Display, TEXT("visitor: %s %s"), *Pair, Var ? *Var->GetString() : TEXT("not found"));
		}
	}
	bTour = Monuments::Flag(CommandPrefix, TEXT("Tour"));
	int32 Quality = QualityLevel;
	if (Monuments::Value(CommandPrefix, TEXT("Quality"), Quality))
	{
		QualityLevel = FMath::Clamp(Quality, 1, 3);
	}
	if (bQualityKeys)
	{
		ApplyQuality(QualityLevel);
	}
	CurrentExposure = TargetExposure();
	Monuments::Value(CommandPrefix, TEXT("Lantern"), LanternCandela);
	Lantern->SetIntensity(LanternCandela);
	Lantern->SetAttenuationRadius(LanternRadius);
	Lantern->SetSourceRadius(5.0f);
	Lantern->SetVisibility(LanternCandela > 0.0f);
	FString ShotsFile;
	if (Monuments::Value(CommandPrefix, TEXT("Shots"), ShotsFile))
	{
		LoadShots(ShotsFile);
	}
	if (Monuments::Value(CommandPrefix, TEXT("InvaderTour"), InvaderTourDir))
	{
		bInvaderTour = true;
		bShowHelp = false;
		bHelpTimedOut = true;
		IFileManager::Get().MakeDirectory(*InvaderTourDir, true);
	}
	bViewTour = Monuments::Flag(CommandPrefix, TEXT("ViewTour"));
	bShotsReady = Shots.Num() > 0 && Monuments::Flag(CommandPrefix, TEXT("ShotsReady"));
	if (bViewTour || bShotsReady)
	{
		Monuments::Value(CommandPrefix, TEXT("ViewTourCount"), ViewTourCount);
		Monuments::Value(CommandPrefix, TEXT("ViewTourMin"), ViewTourMin);
		Monuments::Value(CommandPrefix, TEXT("ViewTourMax"), ViewTourMax);
		Monuments::Value(CommandPrefix, TEXT("ViewTourHold"), ViewTourHold);
		Monuments::Value(CommandPrefix, TEXT("ViewTourFrames"), ViewTourFrames);
		ViewRest.bAlways = true;
		ExposureWatch = FSceneViewExtensions::NewExtension<FMonumentsExposureWatch>();
		// the eye adapts at once (it reaches the same exposure as in play, only sooner): the browser's mobile renderer
		// reads no exposure back, so there the readiness test can only count frames after a jump
		// (-<P>ViewTourExposureSpeed=<EV/s>, 0: the level's own speeds)
		float Speed = 100.0f;
		Monuments::Value(CommandPrefix, TEXT("ViewTourExposureSpeed"), Speed);
		if (Speed > 0.0f)
		{
			FPostProcessSettings& PP = Camera->PostProcessSettings;
			PP.bOverride_AutoExposureSpeedUp = true;
			PP.bOverride_AutoExposureSpeedDown = true;
			PP.AutoExposureSpeedUp = Speed;
			PP.AutoExposureSpeedDown = Speed;
			bInstantExposure = true;
		}
	}
	if (bViewTour)
	{
		bShowHelp = false;
		bHelpTimedOut = true;
	}
	if (bTour)
	{
		const TArray<FName> States = TourStates.Num() > 0 ? TourStates : TArray<FName>{WorldState};
		for (const FName S : States)
		{
			for (int32 i = 0; i < Viewpoints.Num(); ++i)
			{
				if (Viewpoints[i].State.IsNone() || Viewpoints[i].State == S)
				{
					TourSteps.Emplace(S, i);
				}
			}
		}
		IFileManager::Get().Delete(*(FPaths::ProjectSavedDir() / TEXT("Tour/tour.txt")));
	}
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		PC->SetControlRotation(StartRotation());
	}
}

FRotator AMonumentsVisitor::StartRotation() const
{
	const FMonumentsViewpoint& V = Viewpoints[FMath::Clamp(ViewpointIndex, 0, Viewpoints.Num() - 1)];
	return (FromBlender(V.LookAt) - FromBlender(V.Position)).Rotation();
}

AMonumentsInvaders* AMonumentsVisitor::GetInvaders() const
{
	TActorIterator<AMonumentsInvaders> It(GetWorld());
	return It ? *It : nullptr;
}

void AMonumentsVisitor::SetWorldState(FName State)
{
	WorldState = State;
	// Tab goes on from the viewpoint of the same name in the new state
	const int32 Same = FindViewpoint(ViewpointName);
	if (Same >= 0)
	{
		ViewpointIndex = Same;
	}
}

int32 AMonumentsVisitor::FindViewpoint(const FString& Name) const
{
	int32 Any = -1;
	for (int32 i = 0; i < Viewpoints.Num(); ++i)
	{
		if (Viewpoints[i].Name == Name)
		{
			if (Viewpoints[i].State.IsNone() || Viewpoints[i].State == WorldState)
			{
				return i;
			}
			Any = Any < 0 ? i : Any;
		}
	}
	return Any;
}

void AMonumentsVisitor::BuildInput()
{
	if (Mapping)
	{
		return;
	}
	Mapping = NewObject<UInputMappingContext>(this);

	MoveAction = NewAction(this, EInputActionValueType::Axis2D);
	// X right, Y forward
	Mapping->MapKey(MoveAction, EKeys::D);
	AddModifier<UInputModifierNegate>(this, Mapping->MapKey(MoveAction, EKeys::A));
	AddModifier<UInputModifierSwizzleAxis>(this, Mapping->MapKey(MoveAction, EKeys::W));
	{
		FEnhancedActionKeyMapping& S = Mapping->MapKey(MoveAction, EKeys::S);
		AddModifier<UInputModifierSwizzleAxis>(this, S);
		AddModifier<UInputModifierNegate>(this, S);
	}
	Mapping->MapKey(MoveAction, EKeys::Right);
	AddModifier<UInputModifierNegate>(this, Mapping->MapKey(MoveAction, EKeys::Left));
	AddModifier<UInputModifierSwizzleAxis>(this, Mapping->MapKey(MoveAction, EKeys::Up));
	{
		FEnhancedActionKeyMapping& S = Mapping->MapKey(MoveAction, EKeys::Down);
		AddModifier<UInputModifierSwizzleAxis>(this, S);
		AddModifier<UInputModifierNegate>(this, S);
	}
	AddModifier<UInputModifierDeadZone>(this, Mapping->MapKey(MoveAction, EKeys::Gamepad_Left2D));

	LookAction = NewAction(this, EInputActionValueType::Axis2D);
	Mapping->MapKey(LookAction, EKeys::Mouse2D);
	{
		FEnhancedActionKeyMapping& Pad = Mapping->MapKey(LookAction, EKeys::Gamepad_Right2D);
		AddModifier<UInputModifierDeadZone>(this, Pad);
		UInputModifierScalar* Scale = AddModifier<UInputModifierScalar>(this, Pad);
		Scale->Scalar = FVector(4.0, 4.0, 1.0);
	}

	UpDownAction = NewAction(this, EInputActionValueType::Axis1D);
	Mapping->MapKey(UpDownAction, EKeys::E);
	Mapping->MapKey(UpDownAction, EKeys::SpaceBar);
	AddModifier<UInputModifierNegate>(this, Mapping->MapKey(UpDownAction, EKeys::Q));
	AddModifier<UInputModifierNegate>(this, Mapping->MapKey(UpDownAction, EKeys::C));

	JumpAction = NewAction(this, EInputActionValueType::Boolean);
	Mapping->MapKey(JumpAction, EKeys::SpaceBar);
	Mapping->MapKey(JumpAction, EKeys::Gamepad_FaceButton_Bottom);

	SprintAction = NewAction(this, EInputActionValueType::Boolean);
	Mapping->MapKey(SprintAction, EKeys::LeftShift);
	Mapping->MapKey(SprintAction, EKeys::Gamepad_LeftThumbstick);

	FlyAction = NewAction(this, EInputActionValueType::Boolean);
	Mapping->MapKey(FlyAction, EKeys::F);
	Mapping->MapKey(FlyAction, EKeys::Gamepad_FaceButton_Top);

	ZoomAction = NewAction(this, EInputActionValueType::Axis1D);
	Mapping->MapKey(ZoomAction, EKeys::MouseWheelAxis);
	Mapping->MapKey(ZoomAction, EKeys::Equals);
	AddModifier<UInputModifierNegate>(this, Mapping->MapKey(ZoomAction, EKeys::Hyphen));
	Mapping->MapKey(ZoomAction, EKeys::Gamepad_RightTriggerAxis);
	AddModifier<UInputModifierNegate>(this, Mapping->MapKey(ZoomAction, EKeys::Gamepad_LeftTriggerAxis));

	ZoomHoldAction = NewAction(this, EInputActionValueType::Boolean);
	Mapping->MapKey(ZoomHoldAction, EKeys::RightMouseButton);
	Mapping->MapKey(ZoomHoldAction, EKeys::Z);

	ResetAction = NewAction(this, EInputActionValueType::Boolean);
	Mapping->MapKey(ResetAction, EKeys::R);

	ExposureAction = NewAction(this, EInputActionValueType::Axis1D);
	Mapping->MapKey(ExposureAction, EKeys::RightBracket);
	AddModifier<UInputModifierNegate>(this, Mapping->MapKey(ExposureAction, EKeys::LeftBracket));

	ViewpointAction = NewAction(this, EInputActionValueType::Axis1D);
	Mapping->MapKey(ViewpointAction, EKeys::Tab);
	Mapping->MapKey(ViewpointAction, EKeys::Gamepad_RightShoulder);
	AddModifier<UInputModifierNegate>(this, Mapping->MapKey(ViewpointAction, EKeys::Gamepad_LeftShoulder));

	HelpAction = NewAction(this, EInputActionValueType::Boolean);
	Mapping->MapKey(HelpAction, EKeys::H);
	Mapping->MapKey(HelpAction, EKeys::F1);

	if (bQualityKeys)
	{
		QualityAction = NewAction(this, EInputActionValueType::Axis1D);
		Mapping->MapKey(QualityAction, EKeys::One);
		AddModifier<UInputModifierScalar>(this, Mapping->MapKey(QualityAction, EKeys::Two))->Scalar = FVector(2.0, 1.0, 1.0);
		AddModifier<UInputModifierScalar>(this, Mapping->MapKey(QualityAction, EKeys::Three))->Scalar = FVector(3.0, 1.0, 1.0);
	}

	QuitAction = NewAction(this, EInputActionValueType::Boolean);
	Mapping->MapKey(QuitAction, EKeys::Escape);
	Mapping->MapKey(QuitAction, EKeys::Gamepad_Special_Right);
}

void AMonumentsVisitor::PawnClientRestart()
{
	BuildInput();
	Super::PawnClientRestart();
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (UEnhancedInputLocalPlayerSubsystem* Input = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
		{
			Input->ClearAllMappings();
			Input->AddMappingContext(Mapping, 0);
		}
		// BeginPlay runs before the controller possesses the pawn, so the start view is set here too
		if (!bStartViewSet && Viewpoints.Num() > 0)
		{
			PC->SetControlRotation(StartRotation());
			bStartViewSet = true;
		}
	}
}

void AMonumentsVisitor::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	BuildInput();
	UEnhancedInputComponent* In = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!In)
	{
		UE_LOG(LogMonuments, Error, TEXT("visitor: the input component is not an EnhancedInputComponent; check DefaultInput.ini"));
		return;
	}
	In->BindAction(MoveAction, ETriggerEvent::Triggered, this, &AMonumentsVisitor::Move);
	In->BindAction(LookAction, ETriggerEvent::Triggered, this, &AMonumentsVisitor::Look);
	In->BindAction(UpDownAction, ETriggerEvent::Triggered, this, &AMonumentsVisitor::UpDown);
	In->BindAction(JumpAction, ETriggerEvent::Started, this, &ACharacter::Jump);
	In->BindAction(JumpAction, ETriggerEvent::Completed, this, &ACharacter::StopJumping);
	In->BindAction(SprintAction, ETriggerEvent::Started, this, &AMonumentsVisitor::SprintOn);
	In->BindAction(SprintAction, ETriggerEvent::Completed, this, &AMonumentsVisitor::SprintOff);
	In->BindAction(FlyAction, ETriggerEvent::Started, this, &AMonumentsVisitor::ToggleFly);
	In->BindAction(ZoomAction, ETriggerEvent::Triggered, this, &AMonumentsVisitor::Zoom);
	In->BindAction(ZoomHoldAction, ETriggerEvent::Started, this, &AMonumentsVisitor::ZoomHoldOn);
	In->BindAction(ZoomHoldAction, ETriggerEvent::Completed, this, &AMonumentsVisitor::ZoomHoldOff);
	In->BindAction(ResetAction, ETriggerEvent::Started, this, &AMonumentsVisitor::ResetView);
	In->BindAction(ExposureAction, ETriggerEvent::Started, this, &AMonumentsVisitor::NudgeExposure);
	In->BindAction(ViewpointAction, ETriggerEvent::Started, this, &AMonumentsVisitor::NextViewpoint);
	In->BindAction(HelpAction, ETriggerEvent::Started, this, &AMonumentsVisitor::ToggleHelp);
	if (QualityAction)
	{
		In->BindAction(QualityAction, ETriggerEvent::Started, this, &AMonumentsVisitor::SetQuality);
	}
	In->BindAction(QuitAction, ETriggerEvent::Started, this, &AMonumentsVisitor::Quit);
}

bool AMonumentsVisitor::IsFlying() const
{
	return GetCharacterMovement()->MovementMode == MOVE_Flying;
}

void AMonumentsVisitor::Move(const FInputActionValue& Value)
{
	const FVector2D Axis = Value.Get<FVector2D>();
	if (!Controller)
	{
		return;
	}
	const FRotator View = Controller->GetControlRotation();
	// flying goes where the camera looks; walking stays level
	const FRotationMatrix M(IsFlying() ? View : FRotator(0.0, View.Yaw, 0.0));
	AddMovementInput(M.GetUnitAxis(EAxis::X), Axis.Y);
	AddMovementInput(M.GetUnitAxis(EAxis::Y), Axis.X);
}

void AMonumentsVisitor::Look(const FInputActionValue& Value)
{
	// The first moments after start bring a large mouse delta from the cursor being captured, which threw the start
	// view at the ground: look input is ignored until the view is settled. Slower turning when zoomed in.
	if (GetWorld()->GetTimeSeconds() < LookSettleSeconds)
	{
		return;
	}
	const FVector2D Axis = Value.Get<FVector2D>() * (CurrentFov / 90.0f);
	AddControllerYawInput(Axis.X);
	AddControllerPitchInput(-Axis.Y);
}

void AMonumentsVisitor::UpDown(const FInputActionValue& Value)
{
	if (IsFlying())
	{
		AddMovementInput(FVector::UpVector, Value.Get<float>());
	}
}

void AMonumentsVisitor::SprintOn(const FInputActionValue&)
{
	bSprint = true;
	ApplySpeeds();
}

void AMonumentsVisitor::SprintOff(const FInputActionValue&)
{
	bSprint = false;
	ApplySpeeds();
}

void AMonumentsVisitor::ApplySpeeds()
{
	UCharacterMovementComponent* Move = GetCharacterMovement();
	// a stroll or a brisk walk (the Pantheon's, user 2026-11-25)
	Move->MaxWalkSpeed = bSprint ? 625.0f : 299.0f;
	Move->MaxFlySpeed = bSprint ? 2160.0f : 720.0f;
	Move->MaxAcceleration = bSprint ? 2900.0f : 1450.0f;
}

void AMonumentsVisitor::ToggleFly(const FInputActionValue&)
{
	GetCharacterMovement()->SetMovementMode(IsFlying() ? MOVE_Falling : MOVE_Flying);
}

void AMonumentsVisitor::Zoom(const FInputActionValue& Value)
{
	// one wheel notch is about 13 %; 90 degrees (1x) down to 6 degrees (15x)
	TargetFov = FMath::Clamp(TargetFov * FMath::Pow(0.87f, Value.Get<float>()), 6.0f, 90.0f);
}

void AMonumentsVisitor::ZoomHoldOn(const FInputActionValue&)
{
	bZoomHold = true;
}

void AMonumentsVisitor::ZoomHoldOff(const FInputActionValue&)
{
	bZoomHold = false;
}

void AMonumentsVisitor::ResetView(const FInputActionValue&)
{
	TargetFov = 90.0f;
	ExposureOffset = 0.0f;
}

void AMonumentsVisitor::NudgeExposure(const FInputActionValue& Value)
{
	ExposureOffset = FMath::Clamp(ExposureOffset + 0.5f * FMath::Sign(Value.Get<float>()), -4.0f, 4.0f);
}

void AMonumentsVisitor::NextViewpoint(const FInputActionValue& Value)
{
	if (IsTesting())
	{
		return;
	}
	const int32 Step = Value.Get<float>() < 0.0f ? -1 : 1;
	// the next one of the current state
	for (int32 k = 1; k <= Viewpoints.Num(); ++k)
	{
		const int32 i = ((ViewpointIndex + Step * k) % Viewpoints.Num() + Viewpoints.Num()) % Viewpoints.Num();
		if (Viewpoints[i].State.IsNone() || Viewpoints[i].State == WorldState)
		{
			GoTo(i);
			return;
		}
	}
}

void AMonumentsVisitor::PlaceEye(const FVector& Eye, const FVector& LookAt, bool bFly)
{
	SetActorEnableCollision(true);
	GetCharacterMovement()->SetMovementMode(bFly ? MOVE_Flying : MOVE_Falling);
	GetCharacterMovement()->StopMovementImmediately();
	SetActorLocation(Eye - FVector(0.0, 0.0, EyeAboveCapsuleCentre), false, nullptr, ETeleportType::TeleportPhysics);
	if (Controller)
	{
		Controller->SetControlRotation((LookAt - Eye).Rotation());
	}
}

void AMonumentsVisitor::GoTo(int32 Index)
{
	ViewpointIndex = Index;
	const FMonumentsViewpoint& V = Viewpoints[Index];
	ViewpointName = V.Name;
	PlaceEye(FromBlender(V.Position), FromBlender(V.LookAt), V.bFly);
	if (!V.bFly)
	{
		StandOnFreeFloor();   // a viewpoint's eye height need not match the floor exactly
	}
	CurrentExposure = TargetExposure();
}

Monuments::FCapsuleProbe AMonumentsVisitor::MakeProbe() const
{
	return Monuments::FCapsuleProbe(GetWorld(), GetCapsuleComponent()->GetScaledCapsuleRadius(), GetCapsuleComponent()->GetScaledCapsuleHalfHeight(), this);
}

Monuments::EStand AMonumentsVisitor::StandOnFreeFloor()
{
	const FVector Was = GetActorLocation();
	FVector To;
	const Monuments::EStand S = Monuments::FindFreeFloor(MakeProbe(), Was, IsFlying(), To);
	if (S == Monuments::EStand::Moved)
	{
		GetCharacterMovement()->StopMovementImmediately();
		SetActorLocation(To, false, nullptr, ETeleportType::TeleportPhysics);
		GetCharacterMovement()->SetMovementMode(MOVE_Walking);
		GetCharacterMovement()->FindFloor(GetCharacterMovement()->UpdatedComponent->GetComponentLocation(), GetCharacterMovement()->CurrentFloor, false);
		if (!GetCharacterMovement()->CurrentFloor.IsWalkableFloor())
		{
			GetCharacterMovement()->SetMovementMode(MOVE_Falling);
		}
	}
	else if (S == Monuments::EStand::Fly)
	{
		GetCharacterMovement()->StopMovementImmediately();
		if (!To.Equals(Was))
		{
			SetActorLocation(To, false, nullptr, ETeleportType::TeleportPhysics);
		}
		GetCharacterMovement()->SetMovementMode(MOVE_Flying);
	}
	UE_LOG(LogMonuments, Display, TEXT("visitor: stand %s, from %s to %s (Blender m)"), Monuments::StandName(S), *ToBlender(Was).ToString(), *ToBlender(To).ToString());
	return S;
}

void AMonumentsVisitor::ToggleHelp(const FInputActionValue&)
{
	bShowHelp = !bShowHelp;
	bHelpTimedOut = true;   // once toggled by hand, the timer no longer hides it
}

void AMonumentsVisitor::SetQuality(const FInputActionValue& Value)
{
	ApplyQuality(FMath::Clamp(FMath::RoundToInt(Value.Get<float>()), 1, 3));
}

void AMonumentsVisitor::ApplyQuality(int32 Level)
{
	QualityLevel = Level;
	static const int32 Scalability[] = {2, 2, 3};
	static const float ScreenPercentage[] = {50.0f, 67.0f, 67.0f};
	if (UGameUserSettings* Settings = UGameUserSettings::GetGameUserSettings())
	{
		Settings->SetOverallScalabilityLevel(Scalability[Level - 1]);
		// quality only: ApplySettings would also re-apply the saved window mode (a saved fullscreen hung a windowed start)
		Settings->ApplyNonResolutionSettings();
	}
	SetCVar(TEXT("r.ScreenPercentage"), ScreenPercentage[Level - 1]);
}

void AMonumentsVisitor::Quit(const FInputActionValue&)
{
	QuitGame();
}

void AMonumentsVisitor::QuitGame()
{
	UKismetSystemLibrary::QuitGame(this, Cast<APlayerController>(GetController()), EQuitPreference::Quit, false);
}

void AMonumentsVisitor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);

	const float WantFov = bZoomHold ? FMath::Min(TargetFov, 22.0f) : TargetFov;
	CurrentFov = FMath::FInterpTo(CurrentFov, WantFov, DeltaSeconds, 8.0f);
	Camera->SetFieldOfView(CurrentFov);

	// the eye adapts over a second or two
	CurrentExposure = FMath::FInterpTo(CurrentExposure, TargetExposure(), DeltaSeconds, 1.2f);
	Camera->PostProcessSettings.AutoExposureBias = CurrentExposure;

	if (!bHelpTimedOut && GetWorld()->GetTimeSeconds() > HelpSeconds)
	{
		bHelpTimedOut = true;
		bShowHelp = false;   // H brings it back
	}

	// hold the start view until look input is accepted (see Look)
	if (bStartViewSet && !IsTesting() && ViewpointIndex == 0 && Controller && GetWorld()->GetTimeSeconds() < LookSettleSeconds)
	{
		Controller->SetControlRotation(StartRotation());
	}

	if (bTour)
	{
		TickTour(DeltaSeconds);
	}
	if (Shots.Num() > 0)
	{
		TickShots(DeltaSeconds);
	}
	if (bInvaderTour)
	{
		TickInvaderTour(DeltaSeconds);
	}
	if (bViewTour)
	{
		TickViewTour(DeltaSeconds);
	}

	// fell out of the world: back to the first viewpoint
	if (GetActorLocation().Z < FallLimit && !IsTesting())
	{
		UE_LOG(LogMonuments, Warning, TEXT("visitor: fell to %s, back to the start"), *ToBlender(GetActorLocation()).ToString());
		GoTo(FMath::Max(FindViewpoint(Viewpoints[0].Name), 0));
	}
}

void AMonumentsVisitor::TickTour(float DeltaSeconds)
{
	constexpr float StepSeconds = 7.0f;
	if (TourStep < 0 || TourTime >= StepSeconds)
	{
		if (++TourStep >= TourSteps.Num())
		{
			UE_LOG(LogMonuments, Display, TEXT("tour: done"));
			bTour = false;
			QuitGame();
			return;
		}
		TourTime = 0.0f;
		bTourShot = false;
		TourFrames = 0;
		TourFrameTime = 0.0f;
		const FName S = TourSteps[TourStep].Key;
		if (S != WorldState && !S.IsNone())
		{
			RequestWorldState(S);
		}
		bShowHelp = false;
		bHelpTimedOut = true;
		TourTime = -1.0f;   // placed once the world is ready
	}
	if (TourTime < 0.0f)
	{
		if (!IsWorldReady())
		{
			return;
		}
		GoTo(TourSteps[TourStep].Value);
		TourTime = 0.0f;
		return;
	}
	TourTime += DeltaSeconds;
	// walk (or fly) forward for two seconds: checks the floor holds and walls stop the visitor
	if (TourTime > 2.0f && TourTime < 4.0f && Controller)
	{
		const FRotator View = Controller->GetControlRotation();
		AddMovementInput(FRotationMatrix(IsFlying() ? View : FRotator(0.0, View.Yaw, 0.0)).GetUnitAxis(EAxis::X), 1.0f);
	}
	if (TourTime > 4.0f && TourTime <= 6.0f)
	{
		TourFrameTime += DeltaSeconds;
		++TourFrames;
	}
	if (!bTourShot && TourTime > 6.0f)
	{
		bTourShot = true;
		const FVector P = ToBlender(GetActorLocation());
		const FString Line = FString::Printf(TEXT("%d %s%s at (%.2f, %.2f, %.2f) m, %s, %.1f fps (mean over %d frames)"),
			TourStep, WorldState.IsNone() ? TEXT("") : *(WorldState.ToString() + TEXT(" ")), *ViewpointName, P.X, P.Y, P.Z, IsFlying() ? TEXT("flying") : TEXT("walking"),
			TourFrames / FMath::Max(TourFrameTime, 1e-4f), TourFrames);
		UE_LOG(LogMonuments, Display, TEXT("tour: %s"), *Line);
		Monuments::AppendLine(FPaths::ProjectSavedDir() / TEXT("Tour/tour.txt"), Line);
		FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir() / FString::Printf(TEXT("Tour/viewpoint_%02d.png"), TourStep), true, false);
	}
}

void AMonumentsVisitor::LoadShots(const FString& File)
{
	// one shot a line: name  x y z  look-x look-y look-z  [fov [wait-seconds]]  [state=<state>]   (metres, Blender
	// axes; # comments). A short wait after a shot at the same place gives a burst of frames, to measure flicker.
	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *File))
	{
		UE_LOG(LogMonuments, Error, TEXT("shots: cannot read %s"), *File);
		return;
	}
	for (const FString& Raw : Lines)
	{
		const FString Line = Raw.TrimStartAndEnd();
		if (Line.IsEmpty() || Line.StartsWith(TEXT("#")))
		{
			continue;
		}
		TArray<FString> F;
		Line.ParseIntoArrayWS(F);
		FMonumentsShot S;
		for (int32 i = F.Num() - 1; i >= 0; --i)
		{
			if (F[i].StartsWith(TEXT("state=")))
			{
				S.State = FName(*F[i].Mid(6));
				F.RemoveAt(i);
			}
		}
		if (F.Num() < 7)
		{
			continue;
		}
		S.Name = F[0];
		S.Position = FVector(FCString::Atod(*F[1]), FCString::Atod(*F[2]), FCString::Atod(*F[3]));
		S.LookAt = FVector(FCString::Atod(*F[4]), FCString::Atod(*F[5]), FCString::Atod(*F[6]));
		S.Fov = F.Num() > 7 ? FCString::Atof(*F[7]) : 90.0f;
		S.Wait = F.Num() > 8 ? FCString::Atof(*F[8]) : -1.0f;
		Shots.Add(S);
	}
	Monuments::Value(CommandPrefix, TEXT("ShotWait"), ShotWait);
	bShowHelp = false;
	bHelpTimedOut = true;
	UE_LOG(LogMonuments, Display, TEXT("shots: %d from %s"), Shots.Num(), *File);
}

void AMonumentsVisitor::TickShots(float DeltaSeconds)
{
	// fly to each shot, let the lighting and the temporal history settle, screenshot, quit
	ShotTime += DeltaSeconds;
	if (ShotIndex < 0 || (bShotTaken && ShotTime >= ShotNext))
	{
		if (++ShotIndex >= Shots.Num())
		{
			UE_LOG(LogMonuments, Display, TEXT("shots: done"));
			Shots.Empty();
			QuitGame();
			return;
		}
		bShotTaken = false;
		bShotPlaced = false;
	}
	const FMonumentsShot& S = Shots[ShotIndex];
	if (!bShotPlaced)
	{
		if (!S.State.IsNone() && S.State != WorldState)
		{
			RequestWorldState(S.State);
			return;
		}
		if (!IsWorldReady())
		{
			return;
		}
		bShotPlaced = true;
		ShotStart = ShotTime;
		ResetViewReady();
		// a burst at the same place stays put: a teleport cuts the camera and resets the temporal history
		const bool bSamePlace = ShotIndex > 0 && Shots[ShotIndex - 1].Position.Equals(S.Position) && Shots[ShotIndex - 1].LookAt.Equals(S.LookAt)
			&& Shots[ShotIndex - 1].Fov == S.Fov && Shots[ShotIndex - 1].State == S.State;
		if (!bSamePlace)
		{
			const FVector Eye = FromBlender(S.Position);
			GetCharacterMovement()->SetMovementMode(MOVE_Flying);
			GetCharacterMovement()->StopMovementImmediately();
			SetActorEnableCollision(false);
			SetActorLocation(Eye - FVector(0.0, 0.0, EyeAboveCapsuleCentre), false, nullptr, ETeleportType::TeleportPhysics);
			TargetFov = CurrentFov = S.Fov;
			Camera->SetFieldOfView(S.Fov);
			CurrentExposure = TargetExposure();
		}
	}
	if (Controller)
	{
		Controller->SetControlRotation((FromBlender(S.LookAt) - FromBlender(S.Position)).Rotation());
	}
	const float Wait = S.Wait >= 0.0f ? S.Wait : ShotWait;
	FString Why;
	const bool bReady = bShotsReady && !bShotTaken && UpdateViewReady(DeltaSeconds, Why);
	if (!bShotTaken && (ShotTime - ShotStart >= Wait || bReady))
	{
		if (bShotsReady)
		{
			UE_LOG(LogMonuments, Display, TEXT("shots: %s %s after %.2f s (%d frames)%s"), *S.Name, bReady ? TEXT("ready") : TEXT("NOT READY"),
				ShotTime - ShotStart, ViewFrames, bReady ? TEXT("") : *(TEXT(", pending: ") + Why));
		}
		bShotTaken = true;
		ShotNext = ShotTime + (S.Wait >= 0.0f ? 0.0f : 0.5f);
		FString Dir = FPaths::ProjectSavedDir() / TEXT("Shots");
		Monuments::Value(CommandPrefix, TEXT("ShotsOut"), Dir);
		FScreenshotRequest::RequestScreenshot(Dir / FString::Printf(TEXT("%s.png"), *S.Name), false, false);
	}
}

void AMonumentsVisitor::TickInvaderTour(float DeltaSeconds)
{
	AMonumentsInvaders* Inv = GetInvaders();
	if (!Inv || (!IsWorldReady() && InvaderStep < 0))
	{
		return;
	}
	const FString Report = InvaderTourDir / TEXT("report.txt");
	if (InvaderStep < 0)
	{
		// the order: grouped by state, so the world changes as seldom as possible
		for (int32 i = 0; i < Inv->Num(); ++i)
		{
			InvaderOrder.Add(i);
		}
		InvaderOrder.StableSort([Inv](int32 A, int32 B) { return Inv->GetInvaders()[A].State.LexicalLess(Inv->GetInvaders()[B].State); });
		Inv->bPersist = false;
		Inv->ResetFound(false);
		InvaderStep = 0;
		InvaderTime = -1.0f;
		IFileManager::Get().Delete(*Report);
		Monuments::AppendLine(Report, FString::Printf(TEXT("invader tour: %d mosaics"), Inv->Num()));
	}
	const float HalfHeight = GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	if (InvaderStep < InvaderOrder.Num())
	{
		const int32 Index = InvaderOrder[InvaderStep];
		const FMonumentsInvader& I = Inv->GetInvaders()[Index];
		if (InvaderTime < 0.0f)
		{
			if (!I.State.IsNone() && I.State != WorldState)
			{
				RequestWorldState(I.State);
				return;
			}
			if (!IsWorldReady())
			{
				return;
			}
			// stand where the mosaic is to be found, walking, looking at it
			Inv->ResetFound(false);
			Inv->bFinding = false;
			const FVector Centre = I.From + FVector(0.0, 0.0, HalfHeight + 2.0);
			GetCharacterMovement()->SetMovementMode(I.bFly ? MOVE_Flying : MOVE_Falling);
			GetCharacterMovement()->StopMovementImmediately();
			SetActorEnableCollision(true);
			SetActorLocation(Centre, false, nullptr, ETeleportType::TeleportPhysics);
			TargetFov = CurrentFov = 90.0f;
			InvaderTime = 0.0f;
			InvaderFoundAt = -1.0f;
			bInvaderShot = false;
			bInvaderEarlyShot = false;
			bInvaderSettled = false;
			InvaderShotFrames = 0;
			InvaderRest.Reset();
		}
		InvaderTime += DeltaSeconds;
		const FVector Eye = GetActorLocation() + FVector(0.0, 0.0, EyeAboveCapsuleCentre);
		if (Controller)
		{
			Controller->SetControlRotation((I.Position - Eye).Rotation());
		}
		// the waits end early once the visitor is at rest (Monuments::FRestCheck), the find has counted and the
		// textures have streamed in, with -MonumentsFastWaits; the fixed times stay the upper limits (without it: always them)
		bInvaderSettled = bInvaderSettled || InvaderRest.Update(this, DeltaSeconds);
		if (InvaderTime > 0.6f || bInvaderSettled)
		{
			Inv->bFinding = true;    // once standing
		}
		if (InvaderFoundAt < 0.0f && Inv->GetInvaders()[Index].bFound)
		{
			InvaderFoundAt = InvaderTime;
		}
		if (bInvaderShot)
		{
			++InvaderShotFrames;
		}
		else if (InvaderTime > 3.0f || (bInvaderSettled && InvaderFoundAt >= 0.0f && IStreamingManager::Get().GetNumWantingResources() == 0))
		{
			bInvaderShot = true;
			bInvaderEarlyShot = InvaderTime <= 3.0f;
			FScreenshotRequest::RequestScreenshot(InvaderTourDir / FString::Printf(TEXT("%02d_%s.png"), Index, *I.Name), false, false);
		}
		if (InvaderTime > 3.6f || (bInvaderEarlyShot && InvaderShotFrames >= 6))
		{
			FString Why;
			const bool bSee = Inv->CanSee(Index, Eye, true, &Why);
			const FVector Feet = GetActorLocation() - FVector(0.0, 0.0, HalfHeight);
			const bool bStanding = I.bFly ? IsFlying() : GetCharacterMovement()->IsMovingOnGround();
			const float Sink = (Feet.Z - I.From.Z) / 100.0f;
			const bool bPass = InvaderFoundAt >= 0.0f && bStanding && FMath::Abs(Sink) < 0.3f;
			InvaderPassed += bPass ? 1 : 0;
			const FString Line = FString::Printf(TEXT("%s %02d %-14s %-5s found %s, %s, feet %+.2f m from the spot, eye %.2f m from the mosaic%s"),
				bPass ? TEXT("PASS") : TEXT("FAIL"), Index, *I.Name, I.State.IsNone() ? TEXT("") : *I.State.ToString(),
				InvaderFoundAt >= 0.0f ? *FString::Printf(TEXT("after %.1f s"), InvaderFoundAt) : TEXT("NO"),
				I.bFly ? (bStanding ? TEXT("flying") : TEXT("NOT FLYING")) : bStanding ? TEXT("standing") : TEXT("NOT STANDING"), Sink, FVector::Dist(Eye, I.Position) / 100.0,
				bSee ? TEXT("") : *FString::Printf(TEXT(" (not seen now: %s)"), *Why));
			UE_LOG(LogMonuments, Display, TEXT("invader tour: %s"), *Line);
			Monuments::AppendLine(Report, Line);
			++InvaderStep;
			InvaderTime = -1.0f;
		}
		return;
	}
	// then: none of a state's mosaics may show from the first viewpoint in that state
	TArray<FName> States;
	for (const FMonumentsInvader& I : Inv->GetInvaders())
	{
		States.AddUnique(I.State);
	}
	const int32 Audit = InvaderStep - InvaderOrder.Num();
	if (Audit < States.Num())
	{
		if (InvaderTime < 0.0f)
		{
			if (!States[Audit].IsNone() && States[Audit] != WorldState)
			{
				RequestWorldState(States[Audit]);
				return;
			}
			if (!IsWorldReady())
			{
				return;
			}
			GoTo(FMath::Max(FindViewpoint(Viewpoints[0].Name), 0));
			InvaderTime = 0.0f;
			InvaderRest.Reset();
		}
		InvaderTime += DeltaSeconds;
		if (InvaderTime > 1.5f || InvaderRest.Update(this, DeltaSeconds))
		{
			const FVector Eye = GetActorLocation() + FVector(0.0, 0.0, EyeAboveCapsuleCentre);
			const TArray<int32> Seen = Inv->VisibleFrom(Eye, 100000.0f);
			FString Names;
			for (const int32 i : Seen)
			{
				Names += TEXT(" ") + Inv->GetInvaders()[i].Name;
			}
			const FString Line = FString::Printf(TEXT("%s from the start (%s, eye %s m): %d in sight%s"), Seen.Num() ? TEXT("FAIL") : TEXT("PASS"),
				States[Audit].IsNone() ? TEXT("the one state") : *States[Audit].ToString(), *ToBlender(Eye).ToString(), Seen.Num(), *Names);
			UE_LOG(LogMonuments, Display, TEXT("invader tour: %s"), *Line);
			Monuments::AppendLine(Report, Line);
			InvaderPassed += Seen.Num() == 0 ? 1 : 0;
			++InvaderStep;
			InvaderTime = -1.0f;
		}
		return;
	}
	const FString Line = FString::Printf(TEXT("invader tour: %d of %d checks pass"), InvaderPassed, InvaderOrder.Num() + States.Num());
	UE_LOG(LogMonuments, Display, TEXT("%s"), *Line);
	Monuments::AppendLine(Report, Line);
	bInvaderTour = false;
	QuitGame();
}

void AMonumentsVisitor::ResetViewReady()
{
	ViewRest.Reset();
	ViewFrames = 0;
	StreamQuietFrames = 0;
	ExposureSeen.Reset();
	ViewElapsed = 0.0f;
}

bool AMonumentsVisitor::UpdateViewReady(float DeltaSeconds, FString& Why)
{
	// A view is ready for its still once, for the last frames running: the visitor is at rest (Monuments::FRestCheck),
	// nothing is left to stream in (textures, mesh LODs: IStreamingManager), the exposure has settled (the eye
	// adaptation's exposure, as the renderer reads it back, has moved less than ExposureEV over the last ExposureWindow
	// seconds, and the visitor's own exposure bias has reached its target), and the game's own IsViewSettled (figures
	// faded in) agrees; and at least ViewTourMin seconds and ViewTourFrames frames have passed since it was placed
	// (the temporal history: a teleport leaves its blur in the history for a while; dithered LOD changes). The caller keeps the old fixed time as the upper limit.
	const int32 MinFrames = ViewTourFrames;
	constexpr int32 StreamFrames = 5;
	constexpr float ExposureWindow = 0.6f;
	constexpr float ExposureEV = 0.03f;     // the eye adapts at once here, so it follows the picture's own flicker (a crowd)
	ViewElapsed += DeltaSeconds;
	++ViewFrames;
	const bool bRest = ViewRest.Update(this, DeltaSeconds);
	const int32 Wanting = IStreamingManager::Get().GetNumWantingResources();
	StreamQuietFrames = Wanting == 0 ? StreamQuietFrames + 1 : 0;
	const float E = ExposureWatch.IsValid() ? ExposureWatch->Exposure : 0.0f;
	float Spread = -1.0f;
	if (E > 0.0f)
	{
		ExposureSeen.Emplace(ViewElapsed, FMath::Log2(E));
		while (ExposureSeen.Num() > 2 && ExposureSeen[1].Key <= ViewElapsed - ExposureWindow)
		{
			ExposureSeen.RemoveAt(0);
		}
		if (ExposureSeen[0].Key <= ViewElapsed - ExposureWindow)
		{
			float Lo = ExposureSeen[0].Value, Hi = Lo;
			for (const TPair<float, float>& P : ExposureSeen)
			{
				Lo = FMath::Min(Lo, P.Value);
				Hi = FMath::Max(Hi, P.Value);
			}
			Spread = Hi - Lo;
		}
	}
	// no exposure read back (the browser's mobile renderer): settled after MinFrames frames of the instant eye
	const bool bEye = E > 0.0f ? Spread >= 0.0f && Spread < ExposureEV : bInstantExposure && ViewFrames >= MinFrames;
	const bool bExposure = bEye && FMath::Abs(CurrentExposure - TargetExposure()) < 0.01f;
	FString GameWhy;
	const bool bGame = IsViewSettled(&GameWhy);
	const bool bTime = ViewElapsed >= ViewTourMin && ViewFrames >= MinFrames;
	Why.Reset();
	auto Add = [&Why](const FString& S) { Why += (Why.IsEmpty() ? TEXT("") : TEXT(", ")) + S; };
	if (!bRest)
	{
		Add(TEXT("moving"));
	}
	if (StreamQuietFrames < StreamFrames)
	{
		Add(FString::Printf(TEXT("streaming %d"), Wanting));
	}
	if (!bExposure)
	{
		Add(E <= 0.0f ? FString::Printf(TEXT("exposure: none read back, bias %.3f to %.3f"), CurrentExposure, TargetExposure()) : Spread < 0.0f ? FString(TEXT("exposure: too few samples"))
			: FString::Printf(TEXT("exposure moved %.4f EV in %.1f s, bias %.3f to %.3f"), Spread, ExposureWindow, CurrentExposure, TargetExposure()));
	}
	if (!bGame)
	{
		Add(GameWhy.IsEmpty() ? FString(TEXT("game")) : GameWhy);
	}
	if (!bTime)
	{
		Add(TEXT("minimum time"));
	}
	return bRest && StreamQuietFrames >= StreamFrames && bExposure && bGame && bTime;
}

void AMonumentsVisitor::TickViewTour(float DeltaSeconds)
{
	// As the old fixed-time fixtures press the keys: in each state of TourStates the place it starts at (the first:
	// where the visitor starts; then where the state was switched), then Tab through that state's viewpoints.
	ViewTourRun += DeltaSeconds;
	const TArray<FName> States = TourStates.Num() > 0 ? TourStates : TArray<FName>{WorldState};
	FString Dir = FPaths::ProjectSavedDir() / TEXT("ViewTour");
	Monuments::Value(CommandPrefix, TEXT("ViewTourOut"), Dir);
	const FString Report = Dir / TEXT("report.txt");
	if (ViewTourStep < 0)
	{
		if (!IsWorldReady())
		{
			return;
		}
		IFileManager::Get().MakeDirectory(*Dir, true);
		IFileManager::Get().Delete(*Report);
		ViewTourStep = 0;
		ViewTourState = 0;
		ViewTourTime = -1.0f;
		ViewTourRun = 0.0f;
	}
	if (ViewTourTime < 0.0f)
	{
		if (ViewTourState >= States.Num())
		{
			int32 Ready = 0;
			for (const FString& L : ViewTourReport)
			{
				Ready += L.Contains(TEXT(" ready after ")) ? 1 : 0;
			}
			const FString Line = FString::Printf(TEXT("view tour: %d views, %d ready before the upper limit, %.1f s"), ViewTourReport.Num(), Ready, ViewTourRun);
			UE_LOG(LogMonuments, Display, TEXT("%s"), *Line);
			Monuments::AppendLine(Report, Line);
			bViewTour = false;
			UE_LOG(LogMonuments, Display, TEXT("HARNESS EXIT 0"));
			QuitGame();
			return;
		}
		const FName S = States[ViewTourState];
		if (!S.IsNone() && S != WorldState)
		{
			RequestWorldState(S);
			return;
		}
		if (!IsWorldReady())
		{
			return;
		}
		if (ViewTourStep > 0)
		{
			// Tab: the next viewpoint of the current state (NextViewpoint)
			for (int32 k = 1; k <= Viewpoints.Num(); ++k)
			{
				const int32 i = (ViewpointIndex + k) % Viewpoints.Num();
				if (Viewpoints[i].State.IsNone() || Viewpoints[i].State == WorldState)
				{
					GoTo(i);
					break;
				}
			}
		}
		ViewTourShot = FString::Printf(TEXT("v_%s%d"), S.IsNone() ? TEXT("") : *S.ToString().Left(1).ToLower(), ViewTourStep);
		ResetViewReady();
		ViewTourTime = 0.0f;
		ViewTourShotAt = -1.0f;
		return;
	}
	ViewTourTime += DeltaSeconds;
	if (ViewTourShotAt < 0.0f)
	{
		FString Why;
		const bool bReady = UpdateViewReady(DeltaSeconds, Why);
		if (bReady || ViewTourTime >= ViewTourMax)
		{
			ViewTourShotAt = ViewTourTime;
			UE_LOG(LogMonuments, Display, TEXT("HARNESS SHOT %s"), *ViewTourShot);
			const FVector P = ToBlender(GetActorLocation());
			const FString Line = FString::Printf(TEXT("%-6s %-16s %s after %.2f s (%d frames) at (%.1f, %.1f, %.1f) m%s"), *ViewTourShot, *ViewpointName,
				bReady ? TEXT("ready") : TEXT("NOT READY"), ViewTourTime, ViewFrames, P.X, P.Y, P.Z, bReady ? TEXT("") : *(TEXT(", pending: ") + Why));
			UE_LOG(LogMonuments, Display, TEXT("view tour: %s"), *Line);
			ViewTourReport.Add(Line);
			Monuments::AppendLine(Report, Line);
		}
		return;
	}
	// hold the view while the harness takes the page shot, then the next
	if (ViewTourTime - ViewTourShotAt >= ViewTourHold)
	{
		const FName S = States[ViewTourState];
		int32 InState = 0;
		for (const FMonumentsViewpoint& V : Viewpoints)
		{
			InState += (V.State.IsNone() || V.State == S) ? 1 : 0;
		}
		const int32 Count = ViewTourCount > 0 ? FMath::Min(ViewTourCount, InState) : InState;
		if (++ViewTourStep >= Count)
		{
			// the full set ends as the old fixture does: one Tab more (back to the state's first viewpoint), then the
			// switch, so the next state's first view is seen from there
			if (ViewTourCount <= 0 && ViewTourState + 1 < States.Num())
			{
				for (int32 k = 1; k <= Viewpoints.Num(); ++k)
				{
					const int32 i = (ViewpointIndex + k) % Viewpoints.Num();
					if (Viewpoints[i].State.IsNone() || Viewpoints[i].State == WorldState)
					{
						GoTo(i);
						break;
					}
				}
			}
			++ViewTourState;
			ViewTourStep = 0;
		}
		ViewTourTime = -1.0f;
	}
}
