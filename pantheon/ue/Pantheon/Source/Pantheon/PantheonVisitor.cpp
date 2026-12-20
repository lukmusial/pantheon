#include "PantheonVisitor.h"

#include "Camera/CameraComponent.h"
#include "Components/CapsuleComponent.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "F3GhostDriver.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "PantheonLeakTest.h"
#include "UnrealClient.h"

namespace
{
	// Blender metres: the entrance is on +Y, the apse (Jupiter) on -Y
	constexpr float RotundaRadius = 21.72f;   // inner face of the drum
	constexpr float PorticoRear = 33.4f;      // portico rear wall; the door passage runs from here to the drum
	constexpr float DoorPassageHalfWidth = 3.8f;   // the passage through the portico's block (door_hw + 0.75)
	constexpr float DrumOuterRadius = 27.92f;      // outer face of the drum; the lanes beside it are outside
	const FVector2D JupiterXY(0.0f, -22.5f);

	// camera exposure compensation (EV), as in the films: daylight outside, interior, the sunlit Jupiter
	constexpr float OutsideEV = 2.0f;   // 1.5 until the sun went from 4.5 to 3.0 lux (2026-11-23)
	constexpr float InsideEV = 5.0f;
	constexpr float JupiterEV = 3.0f;

	// The capsule is the plugin's default: radius 30, half height 88 cm, the eye 64 cm above its centre (1.52 m).
	TArray<FMonumentsViewpoint> MakeViewpoints()
	{
		// raised viewpoints (attic, dome) are seen flying; the rest walking
		return {
			// on the forecourt's paving, 1.4 below the portico floor (eye 1.6 above it), looking in
			{TEXT("Forecourt"), FVector(0.0, 60.0, 0.2), FVector(0.0, 24.0, 4.5)},
			{TEXT("Portico"), FVector(-3.0, 41.0, 1.6), FVector(0.0, 20.0, 5.0)},
			{TEXT("Bronze doors"), FVector(0.0, 24.0, 1.6), FVector(0.0, 0.0, 6.0)},
			{TEXT("Under the oculus"), FVector(0.0, 0.5, 1.6), FVector(0.0, -2.0, 40.0)},
			{TEXT("Minerva"), FVector(-13.1, -13.1, 1.6), FVector(-16.95, -16.95, 2.6)},
			{TEXT("Ceres"), FVector(-15.7, -6.5, 1.6), FVector(-19.56, -8.1, 3.4)},
			{TEXT("Jupiter"), FVector(0.0, -11.5, 1.6), FVector(0.0, -22.5, 6.0)},
			{TEXT("Attic (flying)"), FVector(8.0, -4.0, 11.0), FVector(20.0, -9.0, 17.0), NAME_None, true},
			{TEXT("Dome (flying)"), FVector(0.0, 12.0, 24.0), FVector(0.0, -10.0, 34.0), NAME_None, true},
		};
	}
}

APantheonVisitor::APantheonVisitor()
{
	CommandPrefix = TEXT("Pantheon");
	Viewpoints = MakeViewpoints();
	// The film look: manual exposure (the level's post-process volume is manual too), keyed by place in
	// TargetExposure; less motion blur than the film (the plugin's), since the viewer turns the camera by hand.
	bManualExposure = true;
	Camera->PostProcessSettings.AutoExposureBias = OutsideEV;
	FallLimit = -2000.0f;   // the ground ends 150 m out
	HelpLines = {
		TEXT("THE PANTHEON, c. 126 AD"),
		TEXT(""),
		TEXT("W A S D / arrows     walk"),
		TEXT("Mouse                look"),
		TEXT("Shift                faster"),
		TEXT("F                    fly / walk"),
		TEXT("E / Space, Q / C     up, down (flying); Space jumps when walking"),
		TEXT("Mouse wheel, + -     zoom (up to 15x)"),
		TEXT("Right mouse / Z      hold to look closer"),
		TEXT("Tab                  next viewpoint"),
		TEXT("[ ]                  darker, brighter"),
		TEXT("R                    reset zoom and brightness"),
		TEXT("1 2 3                quality: smooth, balanced, detailed"),
		TEXT("G                    ghosts in the fog on / off"),
		TEXT("H                    show / hide this help"),
		TEXT("Esc                  quit"),
		TEXT(""),
		TEXT("Seven little tile invaders hide in and around the building."),
	};
}

FTransform APantheonVisitor::StartTransform()
{
	const FMonumentsViewpoint V = MakeViewpoints()[0];
	const FVector Eye = ToUnreal(V.Position);
	const FRotator Rot = (ToUnreal(V.LookAt) - Eye).Rotation();
	return FTransform(FRotator(0.0, Rot.Yaw, 0.0), Eye - FVector(0.0, 0.0, GetDefault<APantheonVisitor>()->EyeAboveCapsuleCentre));
}

void APantheonVisitor::BeginPlay()
{
	Super::BeginPlay();
	if (FParse::Param(FCommandLine::Get(), TEXT("PantheonGhosts")))
	{
		SetGhosts(true);
	}
	FString FilmFile;
	if (FParse::Value(FCommandLine::Get(), TEXT("PantheonFilm="), FilmFile))
	{
		LoadFilm(FilmFile);
	}
	// -PantheonLeakTest=<file>: look for holes in the walls with this capsule, write them out, quit
	FString LeakFile;
	if (FParse::Value(FCommandLine::Get(), TEXT("PantheonLeakTest="), LeakFile))
	{
		RunPantheonLeakTest(GetWorld(), GetCapsuleComponent()->GetUnscaledCapsuleRadius(),
			GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight(), LeakFile, this);
		FPlatformMisc::RequestExit(false);
	}
}

void APantheonVisitor::BuildPantheonInput()
{
	if (PantheonMapping)
	{
		return;
	}
	PantheonMapping = NewObject<UInputMappingContext>(this);
	GhostAction = NewObject<UInputAction>(this);
	GhostAction->ValueType = EInputActionValueType::Boolean;
	PantheonMapping->MapKey(GhostAction, EKeys::G);
}

void APantheonVisitor::PawnClientRestart()
{
	Super::PawnClientRestart();   // the plugin's keys (it clears every mapping first)
	BuildPantheonInput();
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (UEnhancedInputLocalPlayerSubsystem* Input = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
		{
			Input->AddMappingContext(PantheonMapping, 1);
		}
	}
}

void APantheonVisitor::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	BuildPantheonInput();
	if (UEnhancedInputComponent* In = Cast<UEnhancedInputComponent>(PlayerInputComponent))
	{
		In->BindAction(GhostAction, ETriggerEvent::Started, this, &APantheonVisitor::ToggleGhosts);
	}
}

void APantheonVisitor::ToggleGhosts(const FInputActionValue&)
{
	SetGhosts(!Ghosts.IsValid());
}

void APantheonVisitor::SetGhosts(bool bOn, float PrerollSeconds, float PriestPrerollSeconds)
{
	// F3: invisible figures walking through low fog, seen only as the shapes they cut into it
	if (!bOn)
	{
		if (Ghosts.IsValid())
		{
			Ghosts->Destroy();
		}
		Ghosts.Reset();
		return;
	}
	if (Ghosts.IsValid())
	{
		return;
	}
	AF3GhostDriver* D = GetWorld()->SpawnActorDeferred<AF3GhostDriver>(AF3GhostDriver::StaticClass(), FTransform::Identity);
	D->bSpawnScene = true;
	D->PrerollSeconds = PrerollSeconds;
	D->PriestPrerollSeconds = PriestPrerollSeconds;
	D->FinishSpawning(FTransform::Identity);
	Ghosts = D;
}

void APantheonVisitor::ApplyQuality(int32 Level)
{
	// 1 smooth, 2 balanced, 3 detailed: scalability and internal resolution (the plugin's: high, high, epic at
	// 50, 67, 67 %), which temporal super resolution brings back up to the window size. Measured inside the
	// rotunda at 3440x1440 on an M5 Pro (-PantheonTour): high at 50 % about 50 fps, high at 67 % about 33, epic
	// at 67 % about 21; cinematic at 100 % ran at 5 fps for a barely visible gain (crisper coffer shading), so it
	// is not offered.
	Super::ApplyQuality(Level);
	// The oculus shaft is volumetric fog: at the scalability default (16 px froxels, 64 depth slices)
	// the rosettes' shadows and the shaft edge came out as blocks. Finer froxels at every level, plus
	// more depth slices and stronger temporal smoothing; set after the scalability level, which would
	// otherwise reset them.
	// 4-5 px froxels (user, 2026-11-23: still jagged seen from under the oculus at 8 px); the grid
	// stays under the size that overflowed in the films (4 px x 256 slices at full 1080p) even at
	// 3440x1440, since the grid follows the internal resolution (50 % / 67 %)
	static const int32 FogPixels[] = {4, 5, 5};
	static const int32 FogSlices[] = {160, 192, 192};
	auto SetCVar = [](const TCHAR* Name, float V)
	{
		if (IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			C->Set(V, ECVF_SetByCode);
		}
	};
	SetCVar(TEXT("r.VolumetricFog.GridPixelSize"), FogPixels[Level - 1]);
	SetCVar(TEXT("r.VolumetricFog.GridSizeZ"), FogSlices[Level - 1]);
	SetCVar(TEXT("r.VolumetricFog.TemporalReprojection"), 1);
	SetCVar(TEXT("r.VolumetricFog.HistoryWeight"), 0.95f);
	SetCVar(TEXT("r.VolumetricFog.Jitter"), 1);
	// Lumen: denser screen probes and longer accumulation. The half domes over the entrance and the
	// apse are lit only by bounced light and shimmered (user, 2026-11-23); this cut the measured
	// shimmer on the entrance vault by about a quarter at no measurable frame cost.
	SetCVar(TEXT("r.Lumen.ScreenProbeGather.TracingOctahedronResolution"), 16);
	// One screen probe per 12/10/8 pixels instead of 16. Seen wide, the bounce light in the
	// entrance vault was interpolated across probes too far apart and showed as a blocky,
	// shifting mass that zooming in smoothed out (user, 2026-11-23). Costs about a quarter of the
	// frame rate on "smooth" (inside about 55-79 fps at 1920x1080).
	static const int32 ProbeSpacing[] = {12, 10, 8};
	SetCVar(TEXT("r.Lumen.ScreenProbeGather.DownsampleFactor"), ProbeSpacing[Level - 1]);
	SetCVar(TEXT("r.Lumen.ScreenProbeGather.Temporal.MaxFramesAccumulated"), 32);
	// Sun shadows are ray traced (APantheonGameMode::BeginPlay); the fire lights keep virtual shadow maps.
	SetCVar(TEXT("r.Shadow.Virtual.Enable"), 1);
	// The fires' soft shadows: finer pages, more rays and more dither. At the defaults the shadow of a
	// candelabrum's shaft on the side of Jupiter's pedestal came out as a column of jagged triangles,
	// the shadow map's texels drawn large (user, 2026-11-24)
	static const float LocalLodBias[] = {0.0f, -0.5f, -1.0f};
	static const int32 LocalRays[] = {8, 12, 16};
	static const int32 LocalSamples[] = {4, 6, 8};
	SetCVar(TEXT("r.Shadow.Virtual.ResolutionLodBiasLocal"), LocalLodBias[Level - 1]);
	SetCVar(TEXT("r.Shadow.Virtual.SMRT.RayCountLocal"), LocalRays[Level - 1]);
	SetCVar(TEXT("r.Shadow.Virtual.SMRT.SamplesPerRayLocal"), LocalSamples[Level - 1]);
	SetCVar(TEXT("r.Shadow.Virtual.SMRT.TexelDitherScaleLocal"), 4.0f);
}

float APantheonVisitor::TargetExposure() const
{
	const FVector P = ToBlender(GetActorLocation());
	// 0 outside (portico, forecourt, the lanes beside the drum), 1 inside the drum and its recesses
	// (they reach into the wall, beyond RotundaRadius), a ramp through the door passage
	float Inside = 0.0f;
	if (FMath::Abs(P.X) < DoorPassageHalfWidth && P.Y > 0.0f)
	{
		Inside = FMath::Clamp((PorticoRear - P.Y) / (PorticoRear - RotundaRadius), 0.0f, 1.0f);
	}
	else if (FVector2D(P.X, P.Y).Size() < DrumOuterRadius)
	{
		Inside = 1.0f;
	}
	float EV = FMath::Lerp(OutsideEV, InsideEV, Inside);
	// near the sunlit Jupiter his paint clips at the interior exposure
	const float Near = FMath::Clamp((10.0f - FVector2D::Distance(FVector2D(P.X, P.Y), JupiterXY)) / 4.0f, 0.0f, 1.0f);
	EV = FMath::Lerp(EV, JupiterEV, Near * Inside);
	return EV + ExposureOffset;
}

void APantheonVisitor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);   // zoom, exposure, help, the plugin's test modes, the fall back to the start
	if (Film.Num() > 0)
	{
		TickFilm();
	}
}

void APantheonVisitor::LoadFilm(const FString& File)
{
	// -PantheonFilm=<file>: a film recorded from the game itself (user, 2026-11-23: not the full
	// render but the regular game engine). The file lists camera keys, one a line:
	//     seconds  x y z  look-x look-y look-z  fov  exposure      (metres, Blender axes; # comments)
	// The camera flies a smooth curve through them and every frame is saved as a screenshot. Game time
	// advances by exactly one film frame per rendered frame (fixed time step), so the film runs at
	// its own speed however long a frame takes, and the ghosts, which start with the film, are in
	// the same places on every run.
	//   -PantheonFilmOut=<folder>  where the frames go (default Saved/Film)
	//   -PantheonFilmFps=<n>       film frames per second (default 30)
	//   -PantheonFilmWarm=<s>      seconds held on the first key before the film starts, for the
	//                              lighting to settle (default 6)
	//   -PantheonFilmStep=<n>      save only every n-th frame (a quick preview of the path)
	//   -PantheonFilmSpeed=<x>     the whole film that many times faster (user, 2026-11-24: 30 % faster):
	//                              game time advances by x film frames per recorded frame, so camera,
	//                              ghosts and fires all speed up together and the motion stays even
	//                              (no frames are dropped)
	// Two more kinds of line:
	//     preroll <seconds>      the ghosts have been about that long when the film starts
	//     priest <seconds>       and the priest that much longer (to choose the moment of his prayer)
	//     follow <from> <to> <ghost> <back> <side> <height> [ease]
	//                            between those times the camera stands behind that ghost (0-3 the
	//                            worshippers, 4 the priest) as seen from what the keys look at: back
	//                            metres behind it, side to the right, height above the floor, so the
	//                            ghost is in the foreground of where it is going. The keys still give
	//                            what the camera looks at, the field of view and the exposure; ease
	//                            (default 3 s) is the time to move there from the keys' path and back.
	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *File))
	{
		UE_LOG(LogTemp, Error, TEXT("PantheonFilm: cannot read %s"), *File);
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
		if (F[0] == TEXT("preroll") && F.Num() >= 2)
		{
			FilmPreroll = FCString::Atof(*F[1]);
			continue;
		}
		if (F[0] == TEXT("priest") && F.Num() >= 2)
		{
			FilmPriestPreroll = FCString::Atof(*F[1]);
			continue;
		}
		if (F[0] == TEXT("follow") && F.Num() >= 7)
		{
			FFilmFollow W;
			W.T0 = FCString::Atof(*F[1]);
			W.T1 = FCString::Atof(*F[2]);
			W.Ghost = FCString::Atoi(*F[3]);
			W.Back = FCString::Atof(*F[4]);
			W.Side = FCString::Atof(*F[5]);
			W.Height = FCString::Atof(*F[6]);
			W.Ease = F.Num() > 7 ? FMath::Max(FCString::Atof(*F[7]), 0.1f) : 3.0f;
			FilmFollows.Add(W);
			continue;
		}
		if (F.Num() < 9)
		{
			continue;
		}
		FPantheonFilmKey K;
		K.Time = FCString::Atof(*F[0]);
		K.Position = ToUnreal(FVector(FCString::Atod(*F[1]), FCString::Atod(*F[2]), FCString::Atod(*F[3])));
		K.LookAt = ToUnreal(FVector(FCString::Atod(*F[4]), FCString::Atod(*F[5]), FCString::Atod(*F[6])));
		K.Fov = FCString::Atof(*F[7]);
		K.EV = FCString::Atof(*F[8]);
		Film.Add(K);
	}
	if (Film.Num() < 2)
	{
		UE_LOG(LogTemp, Error, TEXT("PantheonFilm: %s has fewer than two keys"), *File);
		Film.Empty();
		return;
	}
	FilmOut = FPaths::ProjectSavedDir() / TEXT("Film");
	FParse::Value(FCommandLine::Get(), TEXT("PantheonFilmOut="), FilmOut);
	FParse::Value(FCommandLine::Get(), TEXT("PantheonFilmFps="), FilmFps);
	FParse::Value(FCommandLine::Get(), TEXT("PantheonFilmStep="), FilmStep);
	FParse::Value(FCommandLine::Get(), TEXT("PantheonFilmSpeed="), FilmSpeed);
	FilmSpeed = FMath::Clamp(FilmSpeed, 0.1f, 10.0f);
	float Warm = 6.0f;
	FParse::Value(FCommandLine::Get(), TEXT("PantheonFilmWarm="), Warm);
	FilmFps = FMath::Clamp(FilmFps, 1.0f, 120.0f);
	FilmStep = FMath::Max(FilmStep, 1);
	FilmWarmFrames = FMath::RoundToInt(Warm * FilmFps);
	FApp::SetUseFixedTimeStep(true);
	FApp::SetFixedDeltaTime(FilmSpeed / FilmFps);
	bShowHelp = false;
	UE_LOG(LogTemp, Display, TEXT("PantheonFilm: %d keys, %.1f s at %.0f fps, frames to %s"), Film.Num(), Film.Last().Time, FilmFps, *FilmOut);
}

void APantheonVisitor::TickFilm()
{
	++FilmTick;
	const int32 Frame = FilmTick - FilmWarmFrames;
	const float Time = FMath::Max(Frame, 0) * FilmSpeed / FilmFps;
	if (Time > Film.Last().Time)
	{
		UE_LOG(LogTemp, Display, TEXT("PantheonFilm: done, %d frames"), Frame);
		Film.Empty();
		UKismetSystemLibrary::QuitGame(this, Cast<APlayerController>(GetController()), EQuitPreference::Quit, false);
		return;
	}
	if (Frame == 0)
	{
		SetGhosts(true, FilmPreroll, FilmPriestPreroll);   // the ghosts' time starts with the film
	}

	// the segment the time falls in, and how far through it
	int32 i = 0;
	while (i < Film.Num() - 2 && Film[i + 1].Time <= Time)
	{
		++i;
	}
	const FPantheonFilmKey& A = Film[i];
	const FPantheonFilmKey& B = Film[i + 1];
	const float Span = FMath::Max(B.Time - A.Time, 0.001f);
	const float U = FMath::Clamp((Time - A.Time) / Span, 0.0f, 1.0f);
	// A curve through the keys with matching speed on both sides of each (Hermite, Catmull-Rom
	// tangents in time). A key that only repeats its neighbour is a hold: the camera stops there.
	auto Curve = [&](FVector FPantheonFilmKey::* Member)
	{
		auto Tangent = [&](int32 k)
		{
			if (k <= 0 || k >= Film.Num() - 1 || (Film[k].*Member).Equals(Film[k - 1].*Member, 1.0)
				|| (Film[k + 1].*Member).Equals(Film[k].*Member, 1.0))
			{
				return FVector::ZeroVector;
			}
			return (Film[k + 1].*Member - Film[k - 1].*Member) / FMath::Max(Film[k + 1].Time - Film[k - 1].Time, 0.001f);
		};
		const float U2 = U * U, U3 = U2 * U;
		return (2.0f * U3 - 3.0f * U2 + 1.0f) * (A.*Member) + (U3 - 2.0f * U2 + U) * Span * Tangent(i)
			+ (-2.0f * U3 + 3.0f * U2) * (B.*Member) + (U3 - U2) * Span * Tangent(i + 1);
	};
	FVector Eye = Curve(&FPantheonFilmKey::Position);
	const FVector LookAt = Curve(&FPantheonFilmKey::LookAt);
	// behind a ghost, over its shoulder towards what the keys look at
	bool bFollow = false;
	for (const FFilmFollow& W : FilmFollows)
	{
		const float In = FMath::Clamp((Time - W.T0) / W.Ease, 0.0f, 1.0f);
		const float Out = FMath::Clamp((W.T1 - Time) / W.Ease, 0.0f, 1.0f);
		const float Weight = In * In * (3.0f - 2.0f * In) * Out * Out * (3.0f - 2.0f * Out);
		const AF3GhostDriver* Driver = Cast<AF3GhostDriver>(Ghosts.Get());
		FVector Feet;
		float Tall = 0.0f;
		if (Weight <= 0.0f || !Driver || !Driver->GetGhostPlace(W.Ghost, Feet, Tall))
		{
			continue;
		}
		const FVector Away = (Feet - LookAt).GetSafeNormal2D();
		const FVector Right = FVector::CrossProduct(FVector::UpVector, -Away);
		const FVector Behind = FVector(Feet.X, Feet.Y, 0.0) + Away * (W.Back * 100.0) + Right * (W.Side * 100.0) + FVector(0.0, 0.0, W.Height * 100.0);
		// the ghost's way is made of short straight pieces: the camera rounds them off
		FilmFollowEye = bFilmFollowing ? FMath::Lerp(FilmFollowEye, Behind, 1.0f - FMath::Exp(-FilmSpeed / (0.4f * FilmFps))) : Behind;
		Eye = FMath::Lerp(Eye, FilmFollowEye, Weight);
		bFollow = true;
		break;
	}
	bFilmFollowing = bFollow;
	const float Ease = U * U * (3.0f - 2.0f * U);
	const float Fov = FMath::Lerp(A.Fov, B.Fov, Ease);
	// The keys give the angle across the frame's long side, which is what the engine's field of view
	// means too (it keeps the angle of the major axis), so an upright frame needs no conversion.

	GetCharacterMovement()->SetMovementMode(MOVE_Flying);
	GetCharacterMovement()->StopMovementImmediately();
	SetActorEnableCollision(false);
	SetActorLocation(Eye - FVector(0.0, 0.0, EyeAboveCapsuleCentre), false, nullptr, ETeleportType::None);
	if (Controller)
	{
		Controller->SetControlRotation((LookAt - Eye).Rotation());
	}
	TargetFov = CurrentFov = Fov;
	Camera->SetFieldOfView(Fov);
	CurrentExposure = FMath::Lerp(A.EV, B.EV, Ease);
	Camera->PostProcessSettings.AutoExposureBias = CurrentExposure;

	if (Frame >= 0 && Frame % FilmStep == 0)
	{
		FScreenshotRequest::RequestScreenshot(FilmOut / FString::Printf(TEXT("frame.%05d.png"), Frame / FilmStep), false, false);
	}
}
