#include "ColosseumArena.h"

#include "Camera/PlayerCameraManager.h"
#include "ColosseumCrowd.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/Texture2D.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "TextureResource.h"

namespace
{
	constexpr int32 MaxPrims = 40;
	constexpr int32 NumFigures = 3;
	constexpr float Pad = 16.0f;          // how far the mist reaches beyond the capsules: HaloReach + BodyNoise, as set below
	const FVector Up(0.0, 0.0, 1.0);
	const TCHAR* PlanePath = TEXT("/Engine/BasicShapes/Plane.Plane");
	const TCHAR* MistPath = TEXT("/Game/Runtime/M_GhostMist.M_GhostMist");

	FVector Fwd(float Yaw) { return FVector(FMath::Cos(FMath::DegreesToRadians(Yaw)), FMath::Sin(FMath::DegreesToRadians(Yaw)), 0.0); }
	FVector RightOf(float Yaw) { return Fwd(Yaw + 90.0f); }
	FVector2D Flat(const FVector& V) { return FVector2D(V.X, V.Y); }
	float YawTo(const FVector2D& From, const FVector2D& To) { return FMath::RadiansToDegrees(FMath::Atan2(To.Y - From.Y, To.X - From.X)); }

	/** Two-bone IK: the middle joint between Root and Target (which is pulled in if out of reach). */
	FVector Limb(const FVector& Root, FVector& Target, float L1, float L2, const FVector& Pole)
	{
		FVector D = Target - Root;
		const float Dist = FMath::Clamp(float(D.Size()), 1.0f, L1 + L2 - 0.5f);
		const FVector Axis = D.GetSafeNormal();
		Target = Root + Axis * Dist;
		const float Along = (L1 * L1 - L2 * L2 + Dist * Dist) / (2.0f * Dist);
		const float Out = FMath::Sqrt(FMath::Max(L1 * L1 - Along * Along, 0.0f));
		const FVector Side = (Pole - Axis * FVector::DotProduct(Pole, Axis)).GetSafeNormal();
		return Root + Axis * Along + Side * Out;
	}

	float Smooth(float U) { return U * U * (3.0f - 2.0f * U); }

	// the emperor's box: the south one of the two on the short axis (bay 60, by the passage of Commodus);
	// Unreal cm, Blender (0, -27)
	const FVector2D ImperialBox(0.0, 2700.0);
	const FVector EmperorAt(0.0, 2760.0, 480.0);      // his seat, on the box floor (podium 4 m + 0.8 m)
}

void AColosseumArena::FEase::Step(float Dt, float SmoothTime)
{
	// critically damped spring (Game Programming Gems 4, 1.10)
	const float Omega = 2.0f / FMath::Max(SmoothTime, 1e-3f);
	const float X = Omega * Dt;
	const float Exp = 1.0f / (1.0f + X + 0.48f * X * X + 0.235f * X * X * X);
	const float Change = Value - Target;
	const float Temp = (Velocity + Omega * Change) * Dt;
	Velocity = (Velocity - Omega * Temp) * Exp;
	Value = Target + (Change + Temp) * Exp;
}

AColosseumArena::AColosseumArena()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

void AColosseumArena::BeginPlay()
{
	Super::BeginPlay();
	Rand.Initialize(130);
	PrimTexture = UTexture2D::CreateTransient(MaxPrims, 3 * NumFigures, PF_A32B32G32R32F);
	if (!PrimTexture || !LoadObject<UMaterialInterface>(nullptr, MistPath) || !LoadObject<UStaticMesh>(nullptr, PlanePath))
	{
		UE_LOG(LogTemp, Error, TEXT("Colosseum: arena ghosts not built (%s)"), MistPath);
		return;
	}
	PrimTexture->SRGB = false;
	PrimTexture->Filter = TF_Nearest;
	PrimTexture->CompressionSettings = TC_HDR;
	PrimTexture->UpdateResource();
	Orbit = Rand.FRandRange(0.0f, UE_TWO_PI);
	SpawnFigure(ERole::Murmillo, FVector2D(-130.0, 0.0));
	SpawnFigure(ERole::Thraex, FVector2D(130.0, 0.0));
	SpawnFigure(ERole::Referee, FVector2D(0.0, 330.0));
	bReady = Figures.Num() == NumFigures;

	// Hadrian in the imperial box (blender/build_colosseum.py imperial_box, floor 4.8 m up), a seated figure of the near crowd's glass, which does not fade with distance here
	UStaticMesh* Seated = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/Runtime/Ghost0.Ghost0"));
	UMaterialInterface* Glass = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/M_NearGhost.M_NearGhost"));
	if (Seated && Glass)
	{
		AStaticMeshActor* E = GetWorld()->SpawnActor<AStaticMeshActor>(EmperorAt, FRotator(0.0, -90.0, 0.0));
		E->SetMobility(EComponentMobility::Movable);
		UStaticMeshComponent* C = E->GetStaticMeshComponent();
		C->SetStaticMesh(Seated);
		UMaterialInstanceDynamic* M = UMaterialInstanceDynamic::Create(Glass, E);
		M->SetScalarParameterValue(TEXT("NearFade"), 1.0e6f);
		M->SetScalarParameterValue(TEXT("Opacity"), 0.8f);
		C->SetMaterial(0, M);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetCastShadow(false);
		E->SetActorHiddenInGame(!bShown);
		Emperor = E;
		Spawned.Add(E);
	}
}

void AColosseumArena::HoldSalute()
{
	Phase = EPhase::Salute;
	PhaseTime = 0.0f;
	bSaluteRaised = false;
}

void AColosseumArena::SetSaluteRaised(bool bRaised)
{
	if (bRaised && !bSaluteRaised)
	{
		Excitement = FMath::Min(1.0f, Excitement + 0.45f);   // the crowd answers the salute
		WaveStrength = 0.6f;
		WaveAngle = UE_HALF_PI;
	}
	bSaluteRaised = bRaised;
}

void AColosseumArena::ForceHit()
{
	bForceHit = true;
	if (Phase == EPhase::Circle || Phase == EPhase::Break)
	{
		Phase = EPhase::Close;
		PhaseTime = 0.0f;
		Attacker = Rand.RandRange(0, 1);
	}
}

void AColosseumArena::StartBout()
{
	FFigure& M = Figures[0];
	FFigure& T = Figures[1];
	M.Raise.Target = T.Raise.Target = 0.0f;
	Mid = MidGoal = 0.5f * (M.Pos + T.Pos);
	Orbit = FMath::Atan2(T.Pos.Y - M.Pos.Y, T.Pos.X - M.Pos.X);
	Gap = FVector2D::Distance(M.Pos, T.Pos);
	MidTimer = 8.0f;
	Phase = EPhase::Circle;
	PhaseTime = 0.0f;
	PhaseLength = 3.0f;
}

void AColosseumArena::SpawnFigure(ERole Role, const FVector2D& Pos)
{
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	AStaticMeshActor* Quad = GetWorld()->SpawnActor<AStaticMeshActor>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
	Quad->SetMobility(EComponentMobility::Movable);
	UStaticMeshComponent* C = Quad->GetStaticMeshComponent();
	C->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, PlanePath));
	C->SetMaterial(0, LoadObject<UMaterialInterface>(nullptr, MistPath));
	C->SetCastShadow(false);
	C->SetVisibleInRayTracing(false);
	C->bAffectDistanceFieldLighting = false;
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Quad->SetActorEnableCollision(false);
	Quad->SetActorHiddenInGame(!bShown);
	UMaterialInstanceDynamic* Mist = C->CreateAndSetMaterialInstanceDynamic(0);
	Mist->SetTextureParameterValue(TEXT("PrimData"), PrimTexture);
	Mist->SetScalarParameterValue(TEXT("Row"), float(Figures.Num()));
	Mist->SetScalarParameterValue(TEXT("Count"), 0.0f);
	// Out in the sun on bright sand, and seen from the seats far off: denser and crisper than the
	// Pantheon's ghosts in the dim rotunda, so shield, helmet and blade read; a little light of their own
	// for the shade, kept low (a glow of 0.35 made soft white blobs of them, renders/crowd1). The mist
	// is lit, so a pale colour in full sun made white plaster of them (renders/crowd4): a darker, cooler
	// colour, thinner mist and a hollower middle leave the sand showing through and the shell as outline.
	float Density = 0.035f;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumArenaDensity="), Density);
	Mist->SetScalarParameterValue(TEXT("Density"), Density);
	Mist->SetScalarParameterValue(TEXT("Hollow"), 0.2f);
	Mist->SetScalarParameterValue(TEXT("Soft"), 3.0f);
	Mist->SetScalarParameterValue(TEXT("BodyNoise"), 2.0f);
	Mist->SetScalarParameterValue(TEXT("Halo"), 0.06f);
	Mist->SetScalarParameterValue(TEXT("HaloReach"), 12.0f);
	Mist->SetScalarParameterValue(TEXT("FeetLow"), 0.7f);
	Mist->SetVectorParameterValue(TEXT("GhostColor"), FLinearColor(0.30f, 0.36f, 0.46f));
	// the exposure of a sunlit arena makes an emissive of 0.1 near white: the glow is a hint for the shade
	float Glow = 0.02f;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumArenaGlow="), Glow);
	Mist->SetVectorParameterValue(TEXT("GhostGlow"), FLinearColor(0.8f * Glow, Glow, 1.4f * Glow));
	Spawned.Add(Quad);

	FFigure& F = Figures.AddDefaulted_GetRef();
	F.Role = Role;
	F.Quad = Quad;
	F.Mist = Mist;
	F.Pos = F.Goal = Pos;
	F.Yaw = F.GoalYaw = Role == ERole::Referee ? -90.0f : (Role == ERole::Murmillo ? 0.0f : 180.0f);
	F.MaxSpeed = Role == ERole::Referee ? 150.0f : 170.0f;
	F.Crouch.Value = F.Crouch.Target = Role == ERole::Referee ? 0.0f : 0.8f;
	F.Lean.Value = F.Lean.Target = Role == ERole::Referee ? 4.0f : 14.0f;
}

void AColosseumArena::SetShown(bool bInShown)
{
	bShown = bInShown;
	for (const FFigure& F : Figures)
	{
		if (AStaticMeshActor* Q = F.Quad.Get())
		{
			Q->SetActorHiddenInGame(!bShown);
		}
	}
	if (AStaticMeshActor* E = Emperor.Get())
	{
		E->SetActorHiddenInGame(!bShown);
	}
}

void AColosseumArena::StartBlow(int32 Who)
{
	FFigure& A = Figures[Who];
	A.StrikeClock = 0.0f;
	A.Strike.Target = 1.0f;
	Figures[1 - Who].Block.Target = 1.0f;
	A.Raise.Target = 0.0f;
	Excitement = FMath::Min(1.0f, Excitement + 0.1f);
}

void AColosseumArena::Direct(float Dt)
{
	PhaseTime += Dt;
	FFigure& M = Figures[0];
	FFigure& T = Figures[1];
	FFigure& R = Figures[2];
	float GapTarget = 260.0f;
	bool bBreak = false;

	switch (Phase)
	{
	case EPhase::Salute:
	{
		// side by side before the box, the referee behind them; on the cue the swords go up
		M.Goal = FVector2D(-170.0, 1450.0);
		T.Goal = FVector2D(170.0, 1450.0);
		R.Goal = FVector2D(0.0, 1050.0);
		for (FFigure* F : {&M, &T, &R})
		{
			F->GoalYaw = YawTo(F->Pos, ImperialBox);
		}
		M.Crouch.Target = T.Crouch.Target = 0.05f;
		M.Lean.Target = T.Lean.Target = 2.0f;
		M.Raise.Target = T.Raise.Target = bSaluteRaised ? 1.0f : 0.0f;
		Excitement = FMath::Max(0.1f, Excitement - Dt * Excitement * 0.18f);
		if (WaveStrength > 0.0f)
		{
			WaveAngle = FMath::UnwindRadians(WaveAngle + 0.55f * Dt);
			WaveStrength = FMath::Max(0.0f, WaveStrength - Dt / 14.0f);
		}
		Mid = 0.5f * (M.Pos + T.Pos);
		return;
	}
	case EPhase::Circle:
		Orbit += OrbitRate * Dt;
		if (PhaseTime > PhaseLength)
		{
			Phase = EPhase::Close;
			PhaseTime = 0.0f;
			Attacker = Rand.RandRange(0, 1);
		}
		break;
	case EPhase::Close:
		GapTarget = 150.0f;
		Mid += FVector2D(FMath::Cos(Orbit), FMath::Sin(Orbit)) * (Attacker == 0 ? 25.0f : -25.0f) * Dt;   // the attacker presses forward
		if (FVector2D::Distance(M.Pos, T.Pos) < 185.0f || PhaseTime > 3.0f)
		{
			Phase = EPhase::Blows;
			PhaseTime = 0.0f;
			BlowsLeft = Rand.RandRange(1, 3);
			NextBlow = 0.1f;
		}
		break;
	case EPhase::Blows:
		GapTarget = 160.0f;
		NextBlow -= Dt;
		if (NextBlow <= 0.0f)
		{
			if (BlowsLeft > 0)
			{
				StartBlow(Attacker);
				--BlowsLeft;
				NextBlow = Rand.FRandRange(0.6f, 0.9f);
			}
			else
			{
				T.Block.Target = M.Block.Target = 0.0f;
				PhaseTime = 0.0f;
				if (Rand.FRand() < 0.35f)
				{
					Attacker = 1 - Attacker;   // a counter-attack
					Phase = EPhase::Close;
				}
				else
				{
					Phase = EPhase::Circle;
					PhaseLength = Rand.FRandRange(3.0f, 5.5f);
					OrbitRate = Rand.FRandRange(0.18f, 0.35f) * (Rand.FRand() < 0.5f ? -1.0f : 1.0f);
				}
			}
		}
		break;
	case EPhase::Break:
		GapTarget = 400.0f;
		bBreak = true;
		if (PhaseTime > 3.2f)
		{
			Phase = EPhase::Circle;
			PhaseTime = 0.0f;
			PhaseLength = Rand.FRandRange(4.0f, 6.0f);
			R.Raise.Target = 0.0f;
		}
		break;
	}

	// a blow: the arm goes out and comes back; at its height it lands or is caught on the shield
	for (int32 i = 0; i < 2; ++i)
	{
		FFigure& A = Figures[i];
		if (A.StrikeClock < 0.0f)
		{
			continue;
		}
		const float Before = A.StrikeClock;
		A.StrikeClock += Dt;
		if (Before < 0.22f && A.StrikeClock >= 0.22f)
		{
			A.Strike.Target = 0.0f;
			FFigure& D = Figures[1 - i];
			const FVector2D Push = (D.Pos - A.Pos).GetSafeNormal();
			if (bForceHit || Rand.FRand() < (BlowsLeft == 0 ? 0.3f : 0.15f))
			{
				bForceHit = false;
				// a hit: the crowd rises, and a wave runs round the cavea from the side the blow was struck towards
				D.Recoil.Target = 1.0f;
				++Hits;
				Mid += Push * 45.0f;
				Excitement = FMath::Min(1.0f, Excitement + 0.6f);
				WaveStrength = 1.0f;
				WaveAngle = FMath::Atan2(Push.Y, Push.X);
				Phase = EPhase::Break;
				PhaseTime = 0.0f;
				BlowsLeft = 0;
				D.Block.Target = 0.0f;
				R.Raise.Target = 1.0f;
				const FVector2D Line(FMath::Cos(Orbit), FMath::Sin(Orbit));
				RefereeSide = FVector2D::DotProduct(R.Pos - Mid, FVector2D(-Line.Y, Line.X)) >= 0.0f ? 1 : -1;
			}
			else
			{
				Mid += Push * 20.0f;   // caught on the shield: the defender gives ground
				++Clashes;
			}
		}
		if (A.StrikeClock > 0.6f)
		{
			A.StrikeClock = -1.0f;
		}
	}
	for (FFigure& F : Figures)
	{
		if (F.Recoil.Target > 0.0f && F.Recoil.Value > 0.9f)
		{
			F.Recoil.Target = 0.0f;
		}
	}

	// the bout wanders slowly about the middle of the arena
	MidTimer -= Dt;
	if (MidTimer <= 0.0f)
	{
		MidTimer = Rand.FRandRange(12.0f, 18.0f);
		const float A = Rand.FRandRange(0.0f, UE_TWO_PI);
		const float K = FMath::Sqrt(Rand.FRand());
		MidGoal = FVector2D(FMath::Cos(A) * 1300.0f, FMath::Sin(A) * 650.0f) * K;
	}
	if (Phase == EPhase::Circle)
	{
		const FVector2D To = MidGoal - Mid;
		Mid += To.GetSafeNormal() * FMath::Min(float(To.Size()), 30.0f * Dt);
	}

	Gap += (GapTarget - Gap) * (1.0f - FMath::Exp(-Dt * 2.5f));
	const FVector2D Line(FMath::Cos(Orbit), FMath::Sin(Orbit));
	M.Goal = Mid - Line * (Gap * 0.5f);
	T.Goal = Mid + Line * (Gap * 0.5f);
	M.GoalYaw = YawTo(M.Pos, T.Pos);
	T.GoalYaw = YawTo(T.Pos, M.Pos);
	for (int32 i = 0; i < 2; ++i)
	{
		FFigure& F = Figures[i];
		F.Crouch.Target = bBreak ? 0.35f : 0.8f;
		F.Lean.Target = bBreak ? 6.0f : 14.0f;
	}

	// the referee keeps to one side of the pair, watching; to part them he steps in between
	const FVector2D Perp(-Line.Y, Line.X);
	if (bBreak)
	{
		R.Goal = Mid + Perp * (40.0f * RefereeSide);
		R.GoalYaw = YawTo(R.Pos, Figures[Attacker].Pos);
	}
	else
	{
		if (Phase == EPhase::Circle && PhaseTime < Dt)
		{
			RefereeSide = FVector2D::DotProduct(R.Pos - Mid, Perp) >= 0.0f ? 1 : -1;
		}
		R.Goal = Mid + Perp * (330.0f * RefereeSide);
		R.GoalYaw = YawTo(R.Pos, Mid);
	}

	// the crowd: excitement dies away over a few seconds; a wave runs round and fades
	Excitement = FMath::Max(0.1f, Excitement - Dt * Excitement * 0.18f);
	if (WaveStrength > 0.0f)
	{
		WaveAngle = FMath::UnwindRadians(WaveAngle + 0.55f * Dt);
		WaveStrength = FMath::Max(0.0f, WaveStrength - Dt / 14.0f);
	}
}

void AColosseumArena::Move(FFigure& F, float Dt) const
{
	const FVector2D To = F.Goal - F.Pos;
	FVector2D Want = To / 0.35f;
	if (Want.Size() > F.MaxSpeed)
	{
		Want = Want.GetSafeNormal() * F.MaxSpeed;
	}
	F.Vel += (Want - F.Vel) * (1.0f - FMath::Exp(-Dt * 7.0f));
	F.Pos += F.Vel * Dt;
	const float Delta = FMath::FindDeltaAngleDegrees(F.Yaw, F.GoalYaw);
	F.Yaw = FRotator::NormalizeAxis(F.Yaw + FMath::Clamp(Delta, -260.0f * Dt, 260.0f * Dt));
	F.Crouch.Step(Dt, 0.35f);
	F.Lean.Step(Dt, 0.25f);
	F.Strike.Step(Dt, 0.06f);
	F.Block.Step(Dt, 0.1f);
	F.Recoil.Step(Dt, 0.1f);
	F.Raise.Step(Dt, 0.3f);
}

void AColosseumArena::StepFeet(FFigure& F, float Dt) const
{
	const FVector Fw = Fwd(F.Yaw), Rt = RightOf(F.Yaw);
	const bool bReferee = F.Role == ERole::Referee;
	FVector2D Home[2];
	for (int32 s = 0; s < 2; ++s)
	{
		const float Side = s == 0 ? -1.0f : 1.0f;
		// a fighter's stance: the shield side forward; the referee stands square
		const FVector Off = bReferee ? Rt * (11.0f * Side) : Fw * (s == 0 ? 17.0f : -17.0f) + Rt * (13.0f * Side);
		Home[s] = F.Pos + Flat(Off) + F.Vel * 0.22f;
	}
	if (!F.bFeetKnown)
	{
		for (int32 s = 0; s < 2; ++s)
		{
			F.Feet[s].Pos = F.Feet[s].To = Home[s];
			F.Feet[s].U = 1.0f;
		}
		F.bFeetKnown = true;
	}
	bool bFlying = false;
	const float StepTime = FMath::Lerp(0.3f, 0.2f, FMath::Clamp(float(F.Vel.Size()) / 150.0f, 0.0f, 1.0f));
	for (FFoot& Foot : F.Feet)
	{
		if (Foot.U < 1.0f)
		{
			Foot.U = FMath::Min(1.0f, Foot.U + Dt / StepTime);
			Foot.Pos = FMath::Lerp(Foot.From, Foot.To, Smooth(Foot.U));
			Foot.Lift = FMath::Sin(UE_PI * Foot.U) * 10.0f;
			bFlying |= Foot.U < 1.0f;
		}
		else
		{
			Foot.Lift = 0.0f;
		}
	}
	F.SinceStep += Dt;
	if (!bFlying && F.SinceStep > 0.04f)
	{
		const float E0 = FVector2D::Distance(F.Feet[0].Pos, Home[0]);
		const float E1 = FVector2D::Distance(F.Feet[1].Pos, Home[1]);
		const int32 s = E0 >= E1 ? 0 : 1;
		if (FMath::Max(E0, E1) > 14.0f)
		{
			FFoot& Foot = F.Feet[s];
			Foot.From = Foot.Pos;
			Foot.To = Home[s] + F.Vel * 0.12f;
			Foot.U = 0.0f;
			F.SinceStep = 0.0f;
		}
	}
}

void AColosseumArena::Build(const FFigure& F, TArray<FPrim>& Out) const
{
	auto Add = [&Out](const FVector& A, const FVector& B, float RA, float RB) { Out.Add({A, B, RA, RB}); };
	const bool bRef = F.Role == ERole::Referee;
	const bool bMurmillo = F.Role == ERole::Murmillo;
	const FVector Fw = Fwd(F.Yaw), Rt = RightOf(F.Yaw);
	const float Lift = F.Feet[0].Lift + F.Feet[1].Lift;

	// trunk: the pelvis over the feet, the spine leaning into the fight, the shoulders turned
	const float Hip = 93.0f * (1.0f - 0.13f * F.Crouch.Value) - 0.25f * Lift;
	const FVector Pelvis = FVector(F.Pos, Hip) - Fw * (8.0f * F.Recoil.Value);
	const float LeanRad = FMath::DegreesToRadians(F.Lean.Value + 12.0f * F.Strike.Value - 18.0f * F.Recoil.Value);
	const FVector Spine = Up * FMath::Cos(LeanRad) + Fw * FMath::Sin(LeanRad);
	const float Twist = FMath::DegreesToRadians(bRef ? 0.0f : -12.0f + 34.0f * F.Strike.Value);
	const FVector Rs = Rt * FMath::Cos(Twist) + Fw * FMath::Sin(Twist);
	const FVector Waist = Pelvis + Spine * 18.0f;
	const FVector Chest = Pelvis + Spine * 36.0f;
	const FVector Neck = Pelvis + Spine * 52.0f;
	const FVector Head = Pelvis + Spine * 64.0f + Fw * 3.0f;
	const FVector Sh[2] = {Chest + Spine * 12.0f - Rs * 19.0f, Chest + Spine * 12.0f + Rs * 19.0f};
	const FVector ShMid = 0.5 * (Sh[0] + Sh[1]);
	const FVector HipJ[2] = {Pelvis - Rt * 10.0f, Pelvis + Rt * 10.0f};

	// head and helmet
	Add(Head, Head, bRef ? 10.5f : 14.5f, bRef ? 10.5f : 14.5f);
	if (bMurmillo)
	{
		Add(Head + Up * 11.0f - Fw * 11.0f, Head + Up * 17.0f + Fw * 5.0f, 4.5f, 3.5f);   // the fish crest
		Add(Head - Up * 5.0f - Rs * 15.0f, Head - Up * 5.0f + Rs * 15.0f, 3.5f, 3.5f);     // the broad brim
	}
	else if (!bRef)
	{
		Add(Head + Up * 11.0f - Fw * 7.0f, Head + Up * 20.0f + Fw * 10.0f, 3.5f, 4.5f);   // the griffin crest, curving forward
	}
	Add(Neck, Head - Spine * 6.0f, 7.5f, 7.5f);
	Add(FMath::Lerp(Sh[0], ShMid, 0.2f), FMath::Lerp(Sh[1], ShMid, 0.2f), 8.5f, 8.5f);
	Add(ShMid - Spine * 3.0f, Chest, 15.0f, 17.0f);
	Add(Chest, Waist, 17.0f, 14.0f);
	Add(Waist, Pelvis, 14.0f, 15.5f);

	// the arms: the weapon in the right hand, the shield on the left; the referee's staff
	FVector Hand[2];
	if (bRef)
	{
		Hand[1] = FMath::Lerp(Sh[1] + Fw * 14.0f - Up * 42.0f + Rt * 6.0f, Sh[1] + Fw * 52.0f + Up * 2.0f, F.Raise.Value);
		Hand[0] = FMath::Lerp(Sh[0] + Fw * 8.0f - Up * 48.0f - Rt * 4.0f, Sh[0] - Rt * 45.0f + Fw * 18.0f + Up * 4.0f, F.Raise.Value);
	}
	else if (bMurmillo)
	{
		Hand[1] = FMath::Lerp(Sh[1] + Fw * 28.0f - Up * 12.0f + Rt * 4.0f, Sh[1] + Fw * 60.0f - Up * 4.0f - Rt * 8.0f, F.Strike.Value);
		Hand[0] = FMath::Lerp(Sh[0] + Fw * 30.0f - Up * 24.0f + Rt * 8.0f, Sh[0] + Fw * 36.0f - Up * 6.0f + Rt * 14.0f, F.Block.Value);
	}
	else
	{
		Hand[1] = FMath::Lerp(Sh[1] + Fw * 26.0f - Up * 6.0f + Rt * 8.0f, Sh[1] + Fw * 56.0f + Up * 8.0f - Rt * 6.0f, F.Strike.Value);
		Hand[0] = FMath::Lerp(Sh[0] + Fw * 30.0f - Up * 15.0f + Rt * 8.0f, Sh[0] + Fw * 34.0f + Up * 4.0f + Rt * 14.0f, F.Block.Value);
	}
	if (!bRef)
	{
		Hand[1] = FMath::Lerp(Hand[1], Sh[1] + Up * 54.0f + Fw * 14.0f + Rt * 6.0f, F.Raise.Value);   // the salute: sword arm up
	}
	for (int32 s = 0; s < 2; ++s)
	{
		const float Side = s == 0 ? -1.0f : 1.0f;
		const FVector Elbow = Limb(Sh[s], Hand[s], 29.0f, 27.0f, -Up + Rt * (0.6f * Side) - Fw * 0.3f);
		const float K = (!bRef && s == 1) ? 1.3f : 1.0f;   // the padded sleeve (manica) of the sword arm
		Add(Sh[s], Elbow, 6.5f * K, 5.5f * K);
		Add(Elbow, Hand[s], 5.5f * K, 4.5f * K);
		Add(Hand[s], Hand[s], 5.0f, 5.0f);
	}
	if (bRef)
	{
		const FVector Dir = FMath::Lerp(Up * 0.9f + Fw * 0.3f, Fw, F.Raise.Value).GetSafeNormal();
		Add(Hand[1] - Dir * 75.0f, Hand[1] + Dir * 60.0f, 2.6f, 2.6f);
	}
	else if (bMurmillo)
	{
		const FVector Blade = FMath::Lerp(FMath::Lerp(Fw * 0.9f + Up * 0.35f, Fw, F.Strike.Value), Up, F.Raise.Value).GetSafeNormal();
		Add(Hand[1] + Blade * 7.0f, Hand[1] + Blade * 52.0f, 3.0f, 2.2f);
		// the curved scutum, from the knee to the shoulder before the body
		const FVector C = Hand[0] + Fw * 7.0f + Up * 4.0f;
		for (int32 k = -1; k <= 1; ++k)
		{
			const FVector Col = C + Rs * (20.0f * k) - Fw * (6.0f * FMath::Abs(k));
			Add(Col - Up * 42.0f, Col + Up * 40.0f, 9.0f, 9.0f);
		}
	}
	else
	{
		const FVector D1 = FMath::Lerp(Fw * 0.8f + Up * 0.5f, Up + Fw * 0.15f, F.Raise.Value).GetSafeNormal();
		const FVector D2 = FMath::Lerp(Fw * 0.9f - Up * 0.45f, Fw * 0.9f + Up * 0.3f, F.Raise.Value).GetSafeNormal();
		const FVector Bend = Hand[1] + D1 * 26.0f;
		Add(Hand[1] + D1 * 6.0f, Bend, 2.8f, 2.6f);   // the sica, bent forward
		Add(Bend, Bend + D2 * 22.0f, 2.6f, 2.0f);
		const FVector C = Hand[0] + Fw * 6.0f;
		for (int32 k = -1; k <= 1; k += 2)
		{
			Add(C + Rs * (12.0f * k) - Up * 22.0f, C + Rs * (12.0f * k) + Up * 22.0f, 11.0f, 11.0f);   // the parmula
		}
	}

	// below the waist: a loincloth and belt for the fighters, a tunic for the referee; legs by IK
	FVector Knee[2], Ankle[2];
	for (int32 s = 0; s < 2; ++s)
	{
		const float Side = s == 0 ? -1.0f : 1.0f;
		Ankle[s] = FVector(F.Feet[s].Pos, 8.0f + F.Feet[s].Lift);
		Knee[s] = Limb(HipJ[s], Ankle[s], 44.0f, 43.0f, Fw + Rt * (0.25f * Side));
		const FVector Toe = Ankle[s] + (Fw + Rt * (0.25f * Side)).GetSafeNormal() * 14.0f - Up * 4.0f;
		const bool bGreave = F.Role == ERole::Thraex || (bMurmillo && s == 0);
		const float Thigh = F.Role == ERole::Thraex ? 11.0f : 9.5f;   // the thraex's quilted leggings
		if (!bRef)
		{
			Add(HipJ[s], Knee[s], Thigh, Thigh - 2.0f);
		}
		Add(Knee[s], Ankle[s], bGreave ? 8.5f : 6.5f, bGreave ? 7.0f : 5.0f);
		Add(Ankle[s], Toe, 5.0f, 4.0f);
	}
	if (bRef)
	{
		for (int32 s = 0; s < 2; ++s)
		{
			Add(HipJ[s], FMath::Lerp(HipJ[s], Knee[s], 0.9f), 13.0f, 12.5f);
		}
		Add(FMath::Lerp(HipJ[0], Knee[0], 0.85f), FMath::Lerp(HipJ[1], Knee[1], 0.85f), 12.0f, 12.0f);
		Add(Pelvis, 0.5 * (Knee[0] + Knee[1]) + Up * 8.0f, 15.5f, 13.0f);
	}
	else
	{
		Add(HipJ[0], HipJ[1], 14.0f, 14.0f);
		Add(Pelvis + Fw * 6.0f, Pelvis + Fw * 9.0f - Up * 20.0f, 9.0f, 7.0f);
	}
}

void AColosseumArena::PlaceQuad(FFigure& F, const TArray<FPrim>& Prims, const FVector& Camera, const FVector& CameraForward) const
{
	AStaticMeshActor* Quad = F.Quad.Get();
	UMaterialInstanceDynamic* Mist = F.Mist.Get();
	if (!Quad || !Mist)
	{
		return;
	}
	FBox Box(ForceInit);
	for (const FPrim& P : Prims)
	{
		Box += P.A;
		Box += P.B;
	}
	const FVector Centre = Box.GetCenter();
	float Radius = 10.0f;
	for (const FPrim& P : Prims)
	{
		Radius = FMath::Max3(Radius, float(FVector::Dist(Centre, P.A)) + P.RA + Pad, float(FVector::Dist(Centre, P.B)) + P.RB + Pad);
	}
	// The quad stands on the near side of that sphere, facing the camera, so every ray into the sphere
	// crosses it first; with the camera inside, it stands just in front of the camera.
	FVector Location, Normal;
	float Half = Radius * 1.2f;
	const FVector To = Camera - Centre;
	const float Dist = To.Size();
	if (Dist > Radius + 40.0f)
	{
		Normal = To / Dist;
		Location = Centre + Normal * Radius;
	}
	else
	{
		Normal = -CameraForward;
		Location = Camera + CameraForward * 20.0;
		Half = 150.0f;
	}
	Quad->SetActorLocationAndRotation(Location, FRotationMatrix::MakeFromZ(Normal).Rotator());
	Quad->SetActorScale3D(FVector(Half / 50.0f));   // the engine's plane is 100 cm across
	const FVector Origin = Quad->GetStaticMeshComponent()->Bounds.Origin;
	Mist->SetVectorParameterValue(TEXT("QuadPos"), FLinearColor(float(Origin.X), float(Origin.Y), float(Origin.Z), 0.0f));
	Mist->SetVectorParameterValue(TEXT("Bound"), FLinearColor(float(Centre.X), float(Centre.Y), float(Centre.Z), Radius));
	Mist->SetVectorParameterValue(TEXT("Anchor"), FLinearColor(float(F.Pos.X), float(F.Pos.Y), 0.0f, FMath::DegreesToRadians(F.Yaw)));
	Mist->SetScalarParameterValue(TEXT("Count"), float(Prims.Num()));
}

void AColosseumArena::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bReady)
	{
		return;
	}
	const float Dt = FMath::Clamp(DeltaSeconds, 0.0f, 0.1f);
	Direct(Dt);
	for (FFigure& F : Figures)
	{
		Move(F, Dt);
		StepFeet(F, Dt);
	}
	if (Crowd)
	{
		Crowd->SetMood(Excitement, WaveAngle, WaveStrength);
	}
	if (!bShown)
	{
		return;
	}

	FVector Camera = FVector::ZeroVector;
	FVector CameraForward = FVector::ForwardVector;
	if (const APlayerController* PC = GetWorld()->GetFirstPlayerController())
	{
		if (PC->PlayerCameraManager)
		{
			Camera = PC->PlayerCameraManager->GetCameraLocation();
			CameraForward = PC->PlayerCameraManager->GetCameraRotation().Vector();
		}
	}
	// the emperor steps aside for a camera at his place (the film's view from the box)
	if (AStaticMeshActor* E = Emperor.Get())
	{
		E->SetActorHiddenInGame(FVector::Dist(Camera, EmperorAt + FVector(0.0, 0.0, 100.0)) < 250.0);
	}
	// three rows of capsules per figure: end A and radius, end B and radius, strength / kind / pad / noise
	TArray<FLinearColor> Data;
	Data.SetNumZeroed(MaxPrims * 3 * NumFigures);
	TArray<FPrim> Prims;
	for (int32 g = 0; g < Figures.Num(); ++g)
	{
		Prims.Reset();
		Build(Figures[g], Prims);
		if (Prims.Num() > MaxPrims)
		{
			Prims.SetNum(MaxPrims);
		}
		PlaceQuad(Figures[g], Prims, Camera, CameraForward);
		for (int32 i = 0; i < Prims.Num(); ++i)
		{
			const FPrim& P = Prims[i];
			Data[(g * 3) * MaxPrims + i] = FLinearColor(float(P.A.X), float(P.A.Y), float(P.A.Z), P.RA);
			Data[(g * 3 + 1) * MaxPrims + i] = FLinearColor(float(P.B.X), float(P.B.Y), float(P.B.Z), P.RB);
			Data[(g * 3 + 2) * MaxPrims + i] = FLinearColor(1.0f, 0.0f, Pad, 0.0f);
		}
	}
	// write the mip and rebuild the resource (UpdateTextureRegions on a transient float texture did
	// not reach the shader in the Pantheon project)
	FTexture2DMipMap& Mip = PrimTexture->GetPlatformData()->Mips[0];
	void* Dest = Mip.BulkData.Lock(LOCK_READ_WRITE);
	FMemory::Memcpy(Dest, Data.GetData(), Data.Num() * sizeof(FLinearColor));
	Mip.BulkData.Unlock();
	PrimTexture->UpdateResource();
}
