#include "ColosseumArena.h"
#include "ColosseumCrowd.h"
#include "ColosseumFigure.h"
#include "GhostGladiator.h"
#include "Components/PoseableMeshComponent.h"
#include "Engine/SkeletalMesh.h"

#include "Camera/PlayerCameraManager.h"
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
	constexpr int32 MaxPrims = 40;        // M_GhostMist reads at most 40 capsules a row (material_lib.GHOST_MIST_HLSL)
	constexpr int32 NumFigures = 8;
	constexpr float Pad = 16.0f;          // how far the mist reaches beyond the capsules: HaloReach + BodyNoise, as set below
	const FVector Up(0.0, 0.0, 1.0);
	const TCHAR* PlanePath = TEXT("/Engine/BasicShapes/Plane.Plane");
	const TCHAR* MistPath = TEXT("/Game/Runtime/M_GhostMist.M_GhostMist");

	// the emperor's box: the south one of the two on the short axis (bay 60); Unreal cm, Blender (0, -27)
	const FVector2D ImperialBox(0.0, 2700.0);
	// the salute line before the box, west to east: the net fighter's pair, the lead pair, the hoplomachus's pair,
	// the provocatores; each fighter two metres from the next
	const int32 LineOrder[4] = {1, 0, 2, 3};
	FVector2D LinePlace(int32 Slot, int32 Side) { return FVector2D(-700.0f + 200.0f * (2 * Slot + Side), 1450.0f); }

	FVector Fwd(float Yaw) { return FVector(FMath::Cos(FMath::DegreesToRadians(Yaw)), FMath::Sin(FMath::DegreesToRadians(Yaw)), 0.0); }
	FVector RightOf(float Yaw) { return Fwd(Yaw + 90.0f); }
	FVector2D Flat(const FVector& V) { return FVector2D(V.X, V.Y); }
	float YawTo(const FVector2D& From, const FVector2D& To) { return FMath::RadiansToDegrees(FMath::Atan2(To.Y - From.Y, To.X - From.X)); }
	float Smooth(float U) { U = FMath::Clamp(U, 0.0f, 1.0f); return U * U * (3.0f - 2.0f * U); }

	/** Two-bone IK: the middle joint between Root and Target (which is pulled in if out of reach). */
	FVector Limb(const FVector& Root, FVector& Target, float L1, float L2, const FVector& Pole)
	{
		const FVector D = Target - Root;
		const float Dist = FMath::Clamp(float(D.Size()), 1.0f, L1 + L2 - 0.5f);
		const FVector Axis = D.GetSafeNormal();
		Target = Root + Axis * Dist;
		const float Along = (L1 * L1 - L2 * L2 + Dist * Dist) / (2.0f * Dist);
		const float Out = FMath::Sqrt(FMath::Max(L1 * L1 - Along * Along, 0.0f));
		const FVector Side = (Pole - Axis * FVector::DotProduct(Pole, Axis)).GetSafeNormal();
		return Root + Axis * Along + Side * Out;
	}

	/** A pose as a row of numbers, for the curve through a move's keys. */
	constexpr int32 Channels = 21;
	void ToRow(const AColosseumArena::FPose& P, float* O)
	{
		const float V[Channels] = {P.PelvisZ, P.Lunge, P.Front, P.Rear, P.Lean, P.LeftFwd, P.Head, P.Kneel, float(P.R.X), float(P.R.Y), float(P.R.Z),
			float(P.L.X), float(P.L.Y), float(P.L.Z), float(P.Blade.X), float(P.Blade.Y), float(P.Blade.Z), P.Tilt, P.Net, P.Grab, P.Side};
		FMemory::Memcpy(O, V, sizeof(V));
	}
	AColosseumArena::FPose FromRow(const float* V)
	{
		AColosseumArena::FPose P;
		P.PelvisZ = V[0]; P.Lunge = V[1]; P.Front = V[2]; P.Rear = V[3]; P.Lean = V[4]; P.LeftFwd = V[5]; P.Head = V[6]; P.Kneel = V[7];
		P.R = FVector(V[8], V[9], V[10]); P.L = FVector(V[11], V[12], V[13]); P.Blade = FVector(V[14], V[15], V[16]); P.Tilt = V[17]; P.Net = V[18]; P.Grab = V[19]; P.Side = V[20];
		return P;
	}

	/** A relative move's pose on another guard: Base plus how far P has come from From. */
	AColosseumArena::FPose Relative(const AColosseumArena::FPose& Base, const AColosseumArena::FPose& P, const AColosseumArena::FPose& From)
	{
		float B[Channels], X[Channels], F[Channels];
		ToRow(Base, B);
		ToRow(P, X);
		ToRow(From, F);
		for (int32 i = 0; i < Channels; ++i)
		{
			B[i] += X[i] - F[i];
		}
		return FromRow(B);
	}

	float Hash01(float X);

	/** Builds a move key by key: each key starts as a copy of the one before. */
	struct FMaker
	{
		AColosseumArena::FMove M;
		AColosseumArena::FPose Guard, P;
		FMaker(const TCHAR* Name, const AColosseumArena::FPose& InGuard) : Guard(InGuard), P(InGuard)
		{
			M.Name = Name;
			M.Keys.Emplace(0.0f, P);
		}
		template <typename F> FMaker& At(float T, F Edit) { Edit(P); M.Keys.Emplace(T, P); return *this; }
		FMaker& Hold(float T) { M.Keys.Emplace(T, P); return *this; }
		FMaker& Back(float T) { P = Guard; M.Keys.Emplace(T, P); return *this; }
		FMaker& Info(float Impact, float Gap, int32 Line, float Hit, float Weight = 1.0f, float Close = 0.0f, bool bStrike = true)
		{
			M.Impact = Impact; M.Gap = Gap; M.Line = Line; M.Hit = Hit; M.Weight = Weight; M.Close = Close; M.bStrike = bStrike;
			return *this;
		}
		FMaker& Touch(float Push, uint8 Contact) { M.Push = Push; M.Contact = Contact; return *this; }
	};

	/** The retiarius after the cast: the trident in both hands, the left forward near the prongs. */
	AColosseumArena::FPose TwoHanded(AColosseumArena::FPose G)
	{
		G.R = FVector(0, -20, 100);
		G.L = FVector(45, -8, 112);
		G.Net = 1.0f;
		return G;
	}
}

AColosseumArena::FPose AColosseumArena::FPose::Lerp(const FPose& B, float T) const
{
	float X[Channels], Y[Channels];
	ToRow(*this, X);
	ToRow(B, Y);
	for (int32 i = 0; i < Channels; ++i)
	{
		X[i] += (Y[i] - X[i]) * T;
	}
	return FromRow(X);
}

AColosseumArena::FPose AColosseumArena::FMove::Sample(float T) const
{
	// a Hermite curve through the keys with Catmull-Rom tangents: the pose passes through each key without
	// stopping, and starts and ends at rest
	if (Keys.Num() == 0)
	{
		return FPose();
	}
	if (T <= Keys[0].Key || Keys.Num() == 1)
	{
		return Keys[0].Value;
	}
	if (T >= Keys.Last().Key)
	{
		return Keys.Last().Value;
	}
	int32 i = 0;
	while (i < Keys.Num() - 2 && Keys[i + 1].Key <= T)
	{
		++i;
	}
	float Row[4][Channels];
	const int32 Idx[4] = {FMath::Max(i - 1, 0), i, i + 1, FMath::Min(i + 2, Keys.Num() - 1)};
	for (int32 k = 0; k < 4; ++k)
	{
		ToRow(Keys[Idx[k]].Value, Row[k]);
	}
	const float T0 = Keys[Idx[0]].Key, T1 = Keys[i].Key, T2 = Keys[i + 1].Key, T3 = Keys[Idx[3]].Key;
	const float Span = FMath::Max(T2 - T1, 1e-3f);
	const float U = (T - T1) / Span, U2 = U * U, U3 = U2 * U;
	const bool bFirst = Idx[0] == i, bLast = Idx[3] == i + 1;
	float Out[Channels];
	for (int32 c = 0; c < Channels; ++c)
	{
		const float M1 = bFirst ? 0.0f : (Row[2][c] - Row[0][c]) / FMath::Max(T2 - T0, 1e-3f) * Span;
		const float M2 = bLast ? 0.0f : (Row[3][c] - Row[1][c]) / FMath::Max(T3 - T1, 1e-3f) * Span;
		Out[c] = (2.0f * U3 - 3.0f * U2 + 1.0f) * Row[1][c] + (U3 - 2.0f * U2 + U) * M1 + (-2.0f * U3 + 3.0f * U2) * Row[2][c] + (U3 - U2) * M2;
	}
	return FromRow(Out);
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

// --------------------------------------------------------------------------
// Guards and moves (reference/fighting.md: the stance table and "Move list for animation")
// --------------------------------------------------------------------------

AColosseumArena::FPose AColosseumArena::GuardOf(EKind Kind) const
{
	FPose G;
	switch (Kind)
	{
	case EKind::Murmillo:      // shield rim just under the eyes, the sword level at the hip behind its right edge
		G.PelvisZ = 78.0f; G.Lean = 17.0f; G.LeftFwd = 30.0f;
		G.R = FVector(5, -22, 98); G.L = FVector(40, 4, 94); G.Blade = FVector(1, 0, 0);
		break;
	case EKind::Secutor:       // as the murmillo, deeper
		G.PelvisZ = 76.0f; G.Lean = 19.0f; G.LeftFwd = 30.0f;
		G.R = FVector(5, -22, 96); G.L = FVector(40, 4, 95); G.Blade = FVector(1, 0, 0);
		break;
	case EKind::Thraex:        // the lowest stance; parmula chin to groin, the sica's curve towards the other, 20 degrees up
		G.PelvisZ = 76.0f; G.Lean = 15.0f; G.LeftFwd = 20.0f;
		G.R = FVector(18, -25, 108); G.L = FVector(38, 6, 112); G.Blade = FVector(0.94, 0, 0.34);
		break;
	case EKind::Hoplomachus:   // low spear guard: hand under the shaft at the hip, point a little down
		G.PelvisZ = 80.0f; G.Lean = 10.0f; G.LeftFwd = 35.0f;
		G.R = FVector(10, -20, 100); G.L = FVector(32, 8, 120); G.Blade = FVector(0.996, 0, -0.09);
		break;
	case EKind::Retiarius:     // with the net: net gathered low behind the right hip, the trident in the left, prongs down
		G.PelvisZ = 84.0f; G.Lean = 8.0f; G.LeftFwd = 45.0f;
		G.R = FVector(-15, -25, 80); G.L = FVector(30, 12, 105); G.Blade = FVector(0.5, 0, -0.85);
		break;
	case EKind::Provocator:    // squarer, a little higher (the chest is armoured); the point past the shield's edge
		G.PelvisZ = 80.0f; G.Lean = 14.0f; G.LeftFwd = 20.0f;
		G.R = FVector(15, -22, 108); G.L = FVector(38, 4, 92); G.Blade = FVector(1, 0, 0);
		break;
	}
	return G;
}

void AColosseumArena::BuildMoves()
{
	using FP = FPose;
	auto Add = [this](EKind K, FMaker& M) { Attacks.FindOrAdd(K).Add(M.M); };

	for (EKind K : {EKind::Murmillo, EKind::Secutor, EKind::Provocator})
	{
		const FPose G = GuardOf(K);
		// M2 / S3: thrust past the shield's right edge at the flank or belly
		FMaker M2(TEXT("thrust"), G);
		M2.At(0.15f, [](FP& P) { P.L.Y += 10; P.L.Z += 5; })
		  .At(0.50f, [](FP& P) { P.Front = 45; P.PelvisZ -= 6; P.Lunge = 40; P.R = FVector(95, 0, 100); P.Blade = FVector(1, 0.15, 0); P.LeftFwd -= 20; })
		  .Back(0.90f).Info(0.50f, 140, 1, 0.14f, 2.0f);
		Add(K, M2);
		// M3: over the rim, down at the neck and shoulder
		FMaker M3(TEXT("over the rim"), G);
		M3.At(0.30f, [](FP& P) { P.R = FVector(-5, -25, 155); P.Blade = FVector(-0.5, 0, 0.87); })
		  .At(0.55f, [](FP& P) { P.R = FVector(75, -5, 140); P.Blade = FVector(0.7, 0.1, -0.7); P.Lean = 30; P.LeftFwd = -10; P.Front = 20; P.Lunge = 20; })
		  .Back(0.90f).Info(0.55f, 120, 0, 0.12f, 1.5f);
		Add(K, M3);
		// M5 / S4 / P5: the boss punch, the whole body behind the shield
		FMaker M5(TEXT("shield punch"), G);
		M5.At(0.10f, [](FP& P) { P.L.X -= 10; })
		  .At(0.35f, [](FP& P) { P.L.X += 35; P.L.Z += 5; P.LeftFwd += 15; P.Lunge = 18; P.Front = 20; })
		  .Back(0.65f).Info(0.35f, 85, 1, 0.05f, 1.0f, 15.0f);
		Add(K, M5);
		if (K == EKind::Murmillo)
		{
			// M4: the lower edge at the other's leading shin
			FMaker M4(TEXT("lower edge"), G);
			M4.At(0.15f, [](FP& P) { P.Tilt = -15; })
			  .At(0.35f, [](FP& P) { P.L.X += 28; P.L.Z -= 10; P.Front = 20; P.Lunge = 15; })
			  .Back(0.65f).Info(0.35f, 90, 2, 0.08f, 0.8f);
			Add(K, M4);
			// M1: the scutum press, shield on shield, pushing him back
			FMaker M1(TEXT("press"), G);
			M1.At(0.25f, [](FP& P) { P.L.X += 15; P.Lean += 5; P.Front = 15; })
			  .At(0.50f, [](FP& P) { P.Lunge = 12; P.Rear = 10; })
			  .At(0.70f, [](FP& P) { P.Lunge = 22; P.L.X += 5; })
			  .At(1.00f, [](FP& P) { P.Lunge = 16; })
			  .At(1.30f, [](FP& P) { P.Lunge = 24; })
			  .Back(1.70f).Info(0.70f, 110, 1, 0.0f, 0.8f, 40.0f, false);
			Add(K, M1);
		}
		if (K == EKind::Secutor)
		{
			// S2: the rush under the trident, three driving steps behind the raised shield, then a blow chained
			FMaker S2(TEXT("rush"), G);
			S2.At(0.15f, [](FP& P) { P.PelvisZ -= 4; P.Head = 10; })
			  .At(0.55f, [](FP& P) { P.L.X += 15; P.L.Z += 10; P.Lean += 6; P.Lunge = 10; })
			  .At(0.95f, [](FP& P) { P.Lunge = 6; })
			  .Back(1.10f).Info(0.95f, 230, 1, 0.0f, 2.0f, 130.0f, false);
			Add(K, S2);
		}
		if (K == EKind::Provocator)
		{
			// P2: across the body to the right flank or armpit, beside the breastplate
			FMaker P2(TEXT("cross thrust"), G);
			P2.At(0.15f, [](FP& P) { P.L.Y += 10; })
			  .At(0.45f, [](FP& P) { P.R = FVector(95, 5, 115); P.Blade = FVector(0.95, 0.15, 0); P.Lunge = 35; P.Front = 35; P.LeftFwd = 5; })
			  .Back(0.80f).Info(0.45f, 100, 1, 0.14f, 1.5f);
			Add(K, P2);
			// P4: low, at the leading thigh above the greave
			FMaker P4(TEXT("low thrust"), G);
			P4.At(0.10f, [](FP& P) { P.L.Z += 5; })
			  .At(0.45f, [](FP& P) { P.R = FVector(85, 0, 80); P.Blade = FVector(0.9, 0.1, -0.4); P.Lunge = 35; P.Front = 35; P.PelvisZ -= 10; })
			  .Back(0.80f).Info(0.45f, 120, 2, 0.14f, 1.0f);
			Add(K, P4);
			// P1: the shields bound, surging and sliding, looking for an opening
			FMaker P1(TEXT("bind"), G);
			P1.At(0.20f, [](FP& P) { P.L.X += 15; P.Front = 10; })
			  .At(0.60f, [](FP& P) { P.Lunge = 8; P.L.X += 5; P.PelvisZ -= 4; })
			  .At(1.00f, [](FP& P) { P.Lunge = 2; P.L.Y -= 6; })
			  .At(1.40f, [](FP& P) { P.Lunge = 9; P.L.Y += 12; })
			  .Back(1.70f).Info(0.20f, 80, 1, 0.0f, 0.7f, 0.0f, false);
			Add(K, P1);
		}
	}
	{
		const FPose G = GuardOf(EKind::Thraex);
		// T1: the hook round the scutum to the back of the leading knee
		FMaker T1(TEXT("hook"), G);
		T1.At(0.20f, [](FP& P) { P.Front = 30; })
		  .At(0.45f, [](FP& P) { P.R = FVector(85, -40, 60); P.Blade = FVector(0.5, 0.5, -0.7); P.Lean = 35; P.PelvisZ = 68; P.Lunge = 30; })
		  .At(0.60f, [](FP& P) { P.R = FVector(60, -30, 55); })
		  .Back(1.00f).Info(0.50f, 110, 2, 0.15f, 2.0f);
		Add(EKind::Thraex, T1);
		// T2: from a deep crouch, rising under the shield to the back of the thigh
		FMaker T2(TEXT("rising thrust"), G);
		T2.At(0.20f, [](FP& P) { P.PelvisZ = 65; P.R = FVector(30, -20, 60); P.Blade = FVector(0.7, 0, 0.7); P.L.Z += 20; })
		  .At(0.45f, [](FP& P) { P.R = FVector(75, -35, 85); P.Lunge = 25; P.Front = 20; })
		  .Back(0.80f).Info(0.45f, 85, 2, 0.18f, 1.2f);
		Add(EKind::Thraex, T2);
		// T3: over the shield, the curved tip drawn across the shoulder blade
		FMaker T3(TEXT("draw cut"), G);
		T3.At(0.25f, [](FP& P) { P.R = FVector(20, -20, 160); P.Blade = FVector(0.3, 0, 0.95); })
		  .At(0.50f, [](FP& P) { P.R = FVector(70, -10, 165); P.Blade = FVector(0.6, 0, -0.8); P.Lean = 25; P.Lunge = 15; })
		  .At(0.70f, [](FP& P) { P.R = FVector(45, -15, 150); })
		  .Back(1.00f).Info(0.50f, 100, 0, 0.12f, 1.2f);
		Add(EKind::Thraex, T3);
		// T5: the advancing double step, a high feint, then the hook low
		FMaker T5(TEXT("double step"), G);
		T5.At(0.20f, [](FP& P) { P.Front = 25; })
		  .At(0.30f, [](FP& P) { P.R = FVector(30, -20, 150); P.Blade = FVector(0.5, 0, 0.85); })
		  .At(0.40f, [](FP& P) { P.Rear = 20; })
		  .At(0.58f, [](FP& P) { P.R = FVector(85, -40, 60); P.Blade = FVector(0.5, 0.5, -0.7); P.Lean = 35; P.PelvisZ = 68; P.Lunge = 30; })
		  .At(0.75f, [](FP& P) { P.R = FVector(60, -30, 55); })
		  .Back(1.10f).Info(0.58f, 160, 2, 0.20f, 1.0f, 60.0f);
		Add(EKind::Thraex, T5);
	}
	{
		const FPose G = GuardOf(EKind::Hoplomachus);
		// H1: low, under the scutum at the leading shin
		FMaker H1(TEXT("low thrust"), G);
		H1.At(0.10f, [](FP& P) { P.Lunge = 5; })
		  .At(0.35f, [](FP& P) { P.R = FVector(65, -10, 80); P.Blade = FVector(0.94, 0.04, -0.34); P.Front = 30; P.Lunge = 25; })
		  .Back(0.70f).Info(0.35f, 210, 2, 0.14f, 1.5f);
		Add(EKind::Hoplomachus, H1);
		// H2: high guard, over the rim at the visor and neck
		FMaker H2(TEXT("high thrust"), G);
		H2.At(0.15f, [](FP& P) { P.R = FVector(0, -25, 150); P.Blade = FVector(1, 0, -0.1); })
		  .At(0.40f, [](FP& P) { P.R = FVector(50, -15, 155); P.Blade = FVector(0.99, 0.12, -0.05); P.Lunge = 20; P.Front = 20; })
		  .Back(0.70f).Info(0.40f, 200, 0, 0.12f, 1.5f);
		Add(EKind::Hoplomachus, H2);
		// H3: feint high, the point dropping a metre, thrust low
		FMaker H3(TEXT("feint high, low"), G);
		H3.At(0.20f, [](FP& P) { P.R = FVector(10, -25, 150); P.Blade = FVector(1, 0, 0.1); P.Front = 15; })
		  .At(0.30f, [](FP& P) { P.R = FVector(20, -15, 110); P.Blade = FVector(0.9, 0, -0.4); })
		  .At(0.55f, [](FP& P) { P.R = FVector(65, -10, 80); P.Blade = FVector(0.94, 0.04, -0.34); P.Lunge = 25; P.Front = 30; })
		  .Back(0.90f).Info(0.55f, 200, 2, 0.30f, 1.0f);
		Add(EKind::Hoplomachus, H3);
		// H4: a stop-thrust at the visor while stepping back from an advance
		FMaker H4(TEXT("stop thrust"), G);
		H4.At(0.25f, [](FP& P) { P.Rear = -30; P.R = FVector(40, -15, 150); P.Blade = FVector(0.99, 0.1, 0.0); })
		  .At(0.55f, [](FP& P) { P.Rear = -10; P.R = FVector(15, -20, 120); })
		  .Back(0.95f).Info(0.25f, 170, 0, 0.10f, 0.8f, -40.0f);
		Add(EKind::Hoplomachus, H4);
	}
	{
		const FPose G = GuardOf(EKind::Retiarius);
		const FPose T = TwoHanded(G);
		// R1: the net cast, underarm and up, released at hand height (Land throws it); always his first move
		FMaker R1(TEXT("net cast"), G);
		R1.At(0.40f, [](FP& P) { P.R = FVector(-45, -30, 80); P.LeftFwd = 60; P.PelvisZ = 80; })
		  .At(0.65f, [](FP& P) { P.R = FVector(55, -10, 130); P.LeftFwd = 10; P.Rear = 30; })
		  .At(1.10f, [](FP& P) { P.R = FVector(30, -15, 110); P.Rear = 0; })
		  .At(1.60f, [&T](FP& P) { P = T; });
		R1.Info(0.65f, 260, 0, 0.35f, 1.0f, 0.0f, false);
		Add(EKind::Retiarius, R1);
		// R2: the two-handed jab at the eye holes, the hands sliding along the shaft
		FMaker R2(TEXT("high jab"), T);
		R2.At(0.10f, [](FP& P) { P.Lunge = 5; })
		  .At(0.30f, [](FP& P) { P.R = FVector(50, -15, 112); P.L = FVector(80, -10, 118); P.Front = 25; P.Lunge = 20; })
		  .Back(0.55f).Info(0.30f, 220, 0, 0.12f, 2.0f);
		Add(EKind::Retiarius, R2);
		// R3: the same, at the leading knee
		FMaker R3(TEXT("low jab"), T);
		R3.At(0.10f, [](FP& P) { P.Lunge = 5; })
		  .At(0.30f, [](FP& P) { P.R = FVector(50, -15, 100); P.L = FVector(80, -10, 85); P.Front = 25; P.Lunge = 18; P.PelvisZ -= 6; })
		  .Back(0.55f).Info(0.30f, 210, 2, 0.14f, 1.5f);
		Add(EKind::Retiarius, R3);
		// R4: wearing-down jabs at the shield, backing off a step with each
		FMaker R4(TEXT("jabs"), T);
		for (int32 k = 0; k < 3; ++k)
		{
			const float T0 = 0.36f * k;
			R4.At(T0 + 0.18f, [](FP& P) { P.R = FVector(45, -15, 105); P.L = FVector(75, -10, 108); P.Lunge = 12; })
			  .At(T0 + 0.36f, [&T](FP& P) { P.R = T.R; P.L = T.L; P.Lunge = 0; P.Rear = -20; });
		}
		R4.Back(1.30f).Info(0.18f, 200, 1, 0.06f, 1.2f, -75.0f);
		Add(EKind::Retiarius, R4);
	}

	// contact (reference/footwork.md section 6): the shield driven from the legs, the shoulder in the clinch, the
	// leading leg hooked, the clinch and the throw; most for the heavy shield men. Impulses from its 6.6 table:
	// a shield push 1.0-2.3 m/s on the other's mass, a throw beyond the 2.5x fall limit
	for (EKind K : {EKind::Murmillo, EKind::Secutor, EKind::Provocator, EKind::Thraex, EKind::Hoplomachus, EKind::Retiarius})
	{
		const bool bHeavy = IsHeavy(K);
		const bool bRet = K == EKind::Retiarius;
		const FPose G = bRet ? TwoHanded(GuardOf(K)) : GuardOf(K);
		const float WDrive = bHeavy ? 1.0f : K == EKind::Hoplomachus ? 0.5f : K == EKind::Thraex ? 0.3f : 0.0f;
		const float WShove = bHeavy ? 0.7f : bRet ? 0.4f : 0.4f;
		const float WTrip = bHeavy ? 0.5f : K == EKind::Thraex ? 0.6f : bRet ? 0.4f : 0.3f;
		const float WThrow = bHeavy ? 0.5f : K == EKind::Thraex ? 0.3f : 0.0f;
		if (WDrive > 0.0f)
		{
			// the shield drive: chambered low, then the boss driven through by the rear leg and the hips (chamber
			// 0.10 s, drive 0.25-0.40 s, recover 0.30 s)
			FMaker D(TEXT("shield drive"), G);
			D.At(0.12f, [](FP& P) { P.L.X -= 8; P.PelvisZ -= 6; P.Lean += 6; })
			 .At(0.42f, [](FP& P) { P.L.X += 34; P.L.Z += 4; P.Lunge = 28; P.Front = 30; P.Rear = 14; P.Lean += 6; P.LeftFwd += 12; })
			 .Hold(0.55f).Back(0.90f).Info(0.42f, 85, 1, 0.10f, WDrive, 25.0f).Touch(bHeavy ? 165.0f : 125.0f, 1);
			Add(K, D);
		}
		{
			// the shoulder shove at close range: the shoulder turned in, the legs drive it
			FMaker S(TEXT("shoulder shove"), G);
			S.At(0.18f, [](FP& P) { P.LeftFwd += 25; P.PelvisZ -= 8; P.Head = 15; })
			 .At(0.40f, [](FP& P) { P.Lunge = 30; P.Front = 26; P.Rear = 12; P.L.X += 12; P.LeftFwd += 12; })
			 .Back(0.80f).Info(0.40f, 62, 1, 0.12f, WShove, 15.0f).Touch(150.0f, 1);
			Add(K, S);
		}
		{
			// the hook of his leading leg (P.Oxy. 466: "sweep and knock his foot out"): the lead foot behind his, the
			// shield up into his chest
			FMaker T(TEXT("trip"), G);
			T.At(0.22f, [](FP& P) { P.Front = 42; P.Lunge = 18; P.PelvisZ -= 6; })
			 .At(0.45f, [](FP& P) { P.L.X += 22; P.L.Z += 8; P.Lean += 6; P.LeftFwd -= 10; P.Lunge = 26; })
			 .Back(0.95f).Info(0.45f, 66, 2, 0.28f, WTrip, 10.0f).Touch(95.0f, 2);
			Add(K, T);
		}
		if (WThrow > 0.0f)
		{
			// the clinch: in, the left hand over his rim (or on his sword wrist), held and pulled, then the hips turned
			// through and he is thrown across the hip
			FMaker C(TEXT("clinch throw"), G);
			C.At(0.30f, [](FP& P) { P.Lunge = 18; P.Front = 22; P.Grab = 1.0f; P.PelvisZ -= 6; })
			 .At(0.75f, [](FP& P) { P.L.X -= 10; P.Lean += 4; P.Grab = 1.0f; })
			 .At(1.05f, [](FP& P) { P.LeftFwd -= 40; P.Lunge = 24; P.Rear = 25; P.Grab = 1.0f; P.PelvisZ -= 4; })
			 .At(1.25f, [](FP& P) { P.Grab = 0.0f; })
			 .Back(1.60f).Info(1.05f, 72, 1, 0.35f, WThrow, 22.0f).Touch(250.0f, 3);
			Add(K, C);
		}
	}
	// the old shield blows push too
	for (EKind K : {EKind::Murmillo, EKind::Secutor, EKind::Provocator})
	{
		for (FMove& M : Attacks.FindChecked(K))
		{
			if (M.Name == TEXT("shield punch")) { M.Push = 120.0f; M.Contact = 1; }
			if (M.Name == TEXT("lower edge")) { M.Push = 60.0f; M.Contact = 1; }
			if (M.Name == TEXT("press") || M.Name == TEXT("bind")) { M.Push = 70.0f; M.Contact = 1; }
		}
	}
	// the reactions: a stagger with the guard broken; a fall (knee, hip, back: 0.7 s to the pelvis down, the shield
	// arm under him with it); getting up shield first, or only to a knee (the appeal)
	for (EKind K : {EKind::Murmillo, EKind::Thraex, EKind::Secutor, EKind::Hoplomachus, EKind::Provocator, EKind::Retiarius})
	{
		const FPose G = GuardOf(K);
		const float Slow = IsHeavy(K) ? 1.25f : K == EKind::Retiarius ? 0.85f : 1.0f;     // getting up: the scutum hampers
		TArray<FMove>& R = Reacts.FindOrAdd(K);
		FMaker St(TEXT("stagger"), G);
		St.At(0.12f, [](FP& P) { P.Lean = -16; P.Head = -14; P.R = FVector(20, -58, 122); P.L = FVector(14, 42, 108); P.PelvisZ -= 4; P.Tilt = -20; })
		  .At(0.45f, [](FP& P) { P.Lean = -6; P.Head = -4; })
		  .Back(1.00f).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
		R.Add(St.M);
		auto DownPose = [](FP& P) { P.Kneel = 0.0f; P.PelvisZ = 14; P.Lunge = -58; P.Lean = -58; P.Head = 26; P.LeftFwd = 30; P.Front = -38; P.Rear = -22;
			P.L = FVector(-62, 34, 16); P.R = FVector(-20, -48, 26); P.Blade = FVector(0.8, -0.5, -0.3); P.Tilt = -75; };
		FMaker Fa(TEXT("fall"), G);
		Fa.At(0.10f, [](FP& P) { P.Lean = -14; P.R = FVector(20, -55, 118); P.L = FVector(10, 42, 100); P.Head = -10; })
		  .At(0.32f, [](FP& P) { P.Kneel = 1.0f; P.PelvisZ = 50; P.Lunge = -16; P.Lean = -12; P.L = FVector(0, 42, 70); P.R = FVector(15, -50, 88); P.Front = -12; })
		  .At(0.68f, [](FP& P) { P.Kneel = 0.4f; P.PelvisZ = 22; P.Lunge = -40; P.Lean = -30; P.L = FVector(-40, 40, 24); P.Head = 12; P.Tilt = -50; P.Front = -30; P.Rear = -15; })
		  .At(0.92f, DownPose)
		  .Hold(8.0f).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
		R.Add(Fa.M);
		FMaker Ri(TEXT("rise"), G);
		Ri.At(0.0f, DownPose)
		  .At(0.55f * Slow, [](FP& P) { P.Lean = 14; P.PelvisZ = 30; P.Lunge = -30; P.Kneel = 0.7f; P.L = FVector(20, 30, 22); P.Tilt = 10; P.Head = 0; P.Front = -20; P.Rear = -15; })
		  .At(1.30f * Slow, [](FP& P) { P.Kneel = 1.0f; P.PelvisZ = 52; P.Lunge = -10; P.Lean = 16; P.L = FVector(34, 12, 72); P.R = FVector(10, -30, 80); P.Blade = FVector(0.9, 0, -0.3); P.Front = -5; P.Rear = -10; })
		  .At(2.10f * Slow, [&G](FP& P) { P = G; P.PelvisZ = G.PelvisZ + 6; P.Lean = G.Lean - 4; })
		  .Back(2.60f * Slow).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
		Ri.M.Keys.RemoveAt(0);
		R.Add(Ri.M);
		FMaker Kn(TEXT("rise to a knee"), G);
		Kn.At(0.0f, DownPose)
		  .At(0.55f * Slow, [](FP& P) { P.Lean = 14; P.PelvisZ = 30; P.Lunge = -30; P.Kneel = 0.7f; P.L = FVector(20, 30, 22); P.Tilt = 10; P.Head = 0; P.Front = -20; P.Rear = -15; })
		  .At(1.30f * Slow, [](FP& P) { P.Kneel = 1.0f; P.PelvisZ = 52; P.Lunge = 0; P.Lean = 6; P.L = FVector(14, 22, 100); P.R = FVector(30, -28, 45); P.Blade = FVector(0.3, 0, -1); P.Front = 10; P.Rear = -25; P.Tilt = 0; })
		  .Hold(9.0f).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
		Kn.M.Keys.RemoveAt(0);
		R.Add(Kn.M);
		// standing over a fallen man: in close, leaning over him, the point down at him
		FMaker Ov(TEXT("stand over"), G);
		Ov.At(0.40f, [](FP& P) { P.Lean += 14; P.PelvisZ -= 4; P.R = FVector(40, -20, 120); P.Blade = FVector(0.6, 0, -0.8); P.Head = 18; })
		  .Hold(9.0f).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
		R.Add(Ov.M);
	}

	// the covers, by line (0 high, 1 middle, 2 low) then 3 a step back: shield up and the head down; the shield
	// across and a brace; the shield down and the leading leg withdrawn. The retiarius, without a shield, sways
	// back, beats the blade aside with the shaft and gives ground, pulls the leg away; 4 is his step back while
	// he still holds the net.
	for (EKind K : {EKind::Murmillo, EKind::Thraex, EKind::Secutor, EKind::Hoplomachus, EKind::Provocator, EKind::Retiarius})
	{
		const bool bRet = K == EKind::Retiarius;
		const FPose G = bRet ? TwoHanded(GuardOf(K)) : GuardOf(K);
		TArray<FMove>& C = Covers.FindOrAdd(K);
		FMaker High(TEXT("cover high"), G), Mid(TEXT("cover"), G), Low(TEXT("cover low"), G), Back(TEXT("step back"), G);
		if (bRet)
		{
			High.At(0.22f, [](FP& P) { P.Lean = -8; P.PelvisZ -= 6; P.Rear = -25; P.Front = -20; P.Head = -8; }).Hold(0.5f).Back(0.85f);
			Mid.At(0.20f, [](FP& P) { P.L.Y += 35; P.R.Y += 20; })
			   .At(0.35f, [](FP& P) { P.L.Z += 6; })
			   .At(0.60f, [](FP& P) { P.L.Y -= 55; P.Rear = -40; }).Back(0.95f);
			Low.At(0.22f, [](FP& P) { P.Front = -30; P.PelvisZ -= 2; P.L.Z -= 25; }).Hold(0.5f).Back(0.85f);
		}
		else
		{
			High.At(0.22f, [](FP& P) { P.L.Z += 15; P.Tilt = 12; P.Head = 10; P.PelvisZ -= 4; }).Hold(0.5f).Back(0.85f);
			Mid.At(0.22f, [](FP& P) { P.L.Y -= 12; P.PelvisZ -= 4; P.Lean += 5; P.Rear = -10; }).Hold(0.5f).Back(0.85f);
			Low.At(0.22f, [](FP& P) { P.L.Z -= 14; P.L.X += 6; P.Front = -20; P.PelvisZ -= 3; }).Hold(0.5f).Back(0.85f);
		}
		Back.At(0.25f, [](FP& P) { P.Rear = -30; P.Front = -30; P.Lean -= 5; P.L.X += 5; }).Hold(0.55f).Back(0.9f);
		for (FMaker* M : {&High, &Mid, &Low, &Back})
		{
			M->Info(0.22f, 0.0f, 1, 0.0f, 1.0f, M == &Back ? -35.0f : 0.0f, false);
			C.Add(M->M);
		}
		if (bRet)
		{
			FMaker NetBack(TEXT("step back"), GuardOf(K));
			NetBack.At(0.25f, [](FP& P) { P.Rear = -30; P.Front = -30; P.Lean -= 5; }).Hold(0.55f).Back(0.9f).Info(0.22f, 0.0f, 1, 0.0f, 1.0f, -35.0f, false);
			C.Add(NetBack.M);
		}
	}

	// between the exchanges (fighting.md 2; the user's note on the 44-74 s clip: "testing the opponent"): each type
	// tests the other with feints, probes and pressure, and answers his. All are played on top of whatever guard he
	// holds (bRelative) and none closes the pair's gap: his own half steps do that (TestOpponent).
	for (EKind K : {EKind::Murmillo, EKind::Thraex, EKind::Secutor, EKind::Hoplomachus, EKind::Provocator, EKind::Retiarius})
	{
		const FPose G = GuardOf(K);
		const bool bRet = K == EKind::Retiarius;
		const bool bHeavyK = IsHeavy(K);
		const bool bThraex = K == EKind::Thraex;
		TArray<FMove>& T = Tests.FindOrAdd(K);
		auto AddTest = [&T](FMaker& M, float Weight)
		{
			M.Info(0.2f, 0.0f, 1, 0.0f, Weight, 0.0f, false);
			M.M.bRelative = true;
			T.Add(M.M);
		};
		// a thrust begun and pulled back: the hand out a third of its reach, the lead foot half a step, the shield opening
		FMaker Ft(TEXT("feint thrust"), G);
		Ft.At(0.10f, [](FP& P) { P.L.Y += 4; P.LeftFwd -= 5; P.R.X -= 4; })
		  .At(0.24f, [bThraex](FP& P) { P.R.X += 30; P.R.Y += 8; P.R.Z -= bThraex ? 12 : 0; P.Lunge += 10; P.Front += 9; P.PelvisZ -= 3; P.LeftFwd -= 12; P.Lean += 4; })
		  .At(0.42f, [](FP& P) { P.R.X -= 30; P.R.Y -= 6; P.Lunge -= 12; P.LeftFwd += 14; P.Lean -= 5; P.Front -= 9; })
		  .Back(0.72f);
		AddTest(Ft, bRet ? 0.7f : 1.0f);
		// the weapon shoulder jerked forward as if to cut, and snapped back
		FMaker Fs(TEXT("feint shoulder"), G);
		Fs.At(0.14f, [](FP& P) { P.LeftFwd -= 14; P.Lean += 5; P.R.X += 10; P.R.Z += 6; P.Head += 4; P.PelvisZ -= 2; P.Side -= 3; })
		  .At(0.30f, [](FP& P) { P.LeftFwd += 18; P.Lean -= 6; P.R.X -= 12; P.Side += 4; })
		  .Back(0.62f);
		AddTest(Fs, bHeavyK ? 1.2f : 0.8f);
		// half a lunge, the lead foot out and back: will he come?
		FMaker Fl(TEXT("feint lunge"), G);
		Fl.At(0.20f, [](FP& P) { P.Front += 22; P.Lunge += 20; P.PelvisZ -= 6; P.Lean += 6; P.R.X += 18; P.LeftFwd -= 10; P.L.X += 6; })
		  .At(0.34f, [](FP& P) { P.Lunge += 2; })
		  .At(0.58f, [](FP& P) { P.Front -= 22; P.Lunge -= 26; P.PelvisZ += 4; P.Lean -= 8; P.R.X -= 20; P.LeftFwd += 12; P.L.X -= 6; })
		  .Back(0.90f);
		AddTest(Fl, bThraex ? 1.2f : bHeavyK || bRet ? 0.5f : 0.8f);
		// a stamp of the lead foot, the body dropping behind the shield
		FMaker Fp(TEXT("feint stamp"), G);
		Fp.At(0.12f, [](FP& P) { P.Front += 10; P.PelvisZ += 1; P.Lean -= 1; })
		  .At(0.24f, [](FP& P) { P.PelvisZ -= 7; P.Lean += 6; P.Head += 4; P.L.X += 8; P.Lunge += 6; P.R.X += 6; })
		  .At(0.46f, [](FP& P) { P.Front -= 10; P.PelvisZ += 5; P.Lean -= 4; P.L.X -= 6; P.Lunge -= 6; })
		  .Back(0.75f);
		AddTest(Fp, bThraex ? 1.0f : bRet ? 0.4f : 0.7f);
		// in and out of measure (Silver's "fly out"): the step itself is TestOpponent's half step; the body leans in with it
		FMaker Fi(TEXT("feint step"), G);
		Fi.At(0.18f, [](FP& P) { P.Lunge += 8; P.Lean += 5; P.PelvisZ -= 4; P.R.X += 8; P.L.X += 4; })
		  .At(0.40f, [](FP& P) { P.Lunge -= 12; P.Lean -= 7; P.PelvisZ += 2; P.R.X -= 8; P.L.X -= 4; })
		  .Back(0.70f);
		AddTest(Fi, bThraex ? 1.5f : K == EKind::Hoplomachus || bRet ? 1.2f : 0.4f);
		if (bRet || K == EKind::Hoplomachus)
		{
			// the long weapon jabbed short at the face or the lead knee and drawn back; the retiarius twice
			FMaker Pt(bRet ? TEXT("probe trident") : TEXT("probe spear"), G);
			Pt.At(0.10f, [bRet](FP& P) { P.R.X -= 6; P.L.X -= bRet ? 4 : 0; })
			  .At(0.26f, [bRet](FP& P) { P.R.X += 40; P.L.X += bRet ? 30 : 0; P.Lunge += 12; P.Front += 10; P.LeftFwd -= 10; P.Lean += 4; })
			  .At(0.44f, [bRet](FP& P) { P.R.X -= 34; P.L.X -= bRet ? 26 : 0; P.Lunge -= 10; P.Front -= 8; });
			if (bRet)
			{
				Pt.At(0.62f, [](FP& P) { P.R.X += 30; P.L.X += 24; P.Lunge += 8; P.Front += 6; P.R.Z -= 14; P.L.Z -= 10; })
				  .At(0.80f, [](FP& P) { P.R.X -= 30; P.L.X -= 24; P.Lunge -= 10; P.Front -= 8; P.R.Z += 14; P.L.Z += 10; })
				  .Back(1.05f);
			}
			else
			{
				Pt.Back(0.72f);
			}
			AddTest(Pt, 1.5f);
		}
		else
		{
			// the blade jabbed short, out of reach, to see what the shield does
			FMaker Pb(TEXT("probe"), G);
			Pb.At(0.08f, [](FP& P) { P.R.X -= 5; })
			  .At(0.24f, [bThraex](FP& P) { P.R.X += 34; P.R.Y += 10; P.R.Z -= bThraex ? 10 : -2; P.LeftFwd -= 10; P.Lunge += 8; P.Front += 6; })
			  .At(0.42f, [](FP& P) { P.R.X -= 26; P.LeftFwd += 8; P.Lunge -= 6; P.Front -= 6; })
			  .Back(0.70f);
			AddTest(Pb, 1.0f);
		}
		if (!bRet)
		{
			// the shield's rim pushed at him, out of reach
			FMaker Pr(TEXT("probe rim"), G);
			Pr.At(0.10f, [](FP& P) { P.L.X -= 4; })
			  .At(0.28f, [](FP& P) { P.L.X += 20; P.L.Z += 4; P.Tilt += 6; P.Lunge += 8; P.LeftFwd += 8; P.Lean += 3; })
			  .At(0.44f, [](FP& P) { P.L.X -= 14; P.Lunge -= 6; })
			  .Back(0.72f);
			AddTest(Pr, bHeavyK || K == EKind::Provocator ? 1.5f : 0.6f);
		}
		if (bRet)
		{
			// the net swung back and out as if to cast it, and held
			FMaker Fn(TEXT("feint net"), G);
			Fn.At(0.18f, [](FP& P) { P.L += FVector(-15, 20, 18); P.LeftFwd += 14; P.PelvisZ -= 3; })
			  .At(0.36f, [](FP& P) { P.L += FVector(60, -22, -6); P.LeftFwd -= 22; P.Lean += 6; P.PelvisZ -= 3; P.Lunge += 8; })
			  .At(0.58f, [](FP& P) { P.L += FVector(-45, 2, -12); P.LeftFwd += 8; P.Lunge -= 8; P.PelvisZ += 3; })
			  .Back(0.90f);
			AddTest(Fn, 1.3f);
		}
		if (bHeavyK || K == EKind::Provocator)
		{
			// crowding him back behind the shield (TestOpponent moves the pair towards him while it lasts)
			FMaker Pp(TEXT("press"), G);
			Pp.At(0.25f, [](FP& P) { P.L.X += 10; P.L.Z += 3; P.Lean += 6; P.PelvisZ -= 4; P.Lunge += 10; P.Head += 6; P.Tilt += 4; })
			  .Hold(1.20f)
			  .Back(1.60f);
			AddTest(Pp, K == EKind::Secutor ? 1.8f : K == EKind::Murmillo ? 1.3f : 1.0f);
		}

		// the answers: a flinch behind the shield (or away from the trident's line), a re-guard, a slip to either side
		TArray<FMove>& A = Answers.FindOrAdd(K);
		FMaker Fc(TEXT("flinch"), G), Rg(TEXT("re-guard"), G), Sl(TEXT("slip left"), G), Sr(TEXT("slip right"), G);
		if (bRet)
		{
			Fc.At(0.08f, [](FP& P) { P.Lean -= 8; P.PelvisZ -= 4; P.Head -= 4; P.Lunge -= 8; P.R.Z += 6; P.L.Z += 6; });
		}
		else
		{
			Fc.At(0.08f, [](FP& P) { P.L.Z += 10; P.L.X += 4; P.Tilt += 8; P.Head += 8; P.Lean -= 5; P.PelvisZ -= 4; P.R.Z += 5; P.Lunge -= 6; });
		}
		Fc.At(0.22f, [](FP& P) { P.L.Z -= 3; P.Head -= 3; P.Lunge += 2; }).Back(0.60f);
		Rg.At(0.14f, [](FP& P) { P.L.Y -= 6; P.L.X += 6; P.R.Z += 5; P.R.X -= 4; P.LeftFwd += 6; P.PelvisZ -= 2; })
		  .At(0.30f, [](FP& P) { P.L.Y += 3; P.LeftFwd -= 3; })
		  .Back(0.62f);
		Sl.At(0.14f, [](FP& P) { P.Side -= 11; P.PelvisZ -= 5; P.Lean += 3; P.Head += 4; P.Lunge -= 4; P.L.Y += 5; P.R.Y += 5; })
		  .At(0.32f, [](FP& P) { P.Side += 2; })
		  .Back(0.66f);
		Sr.At(0.14f, [](FP& P) { P.Side += 11; P.PelvisZ -= 5; P.Lean += 3; P.Head += 4; P.Lunge -= 4; P.L.Y -= 5; P.R.Y -= 5; })
		  .At(0.32f, [](FP& P) { P.Side -= 2; })
		  .Back(0.66f);
		for (FMaker* M : {&Fc, &Rg, &Sl, &Sr})
		{
			M->Info(0.1f, 0.0f, 1, 0.0f, 1.0f, 0.0f, false);
			M->M.bRelative = true;
			A.Add(M->M);
		}
	}
}

void AColosseumArena::TestOpponent(FBout& B, FFigure& F, FFigure& O, float Dt)
{
	// testing the other between the exchanges (fighting.md 2 and 3; the user's note on the 44-74 s clip): a feint, a
	// probe out of reach, pressure behind the shield; the other answers them, after his reaction time
	// his own half step in or out, held, then the next (in and out of measure: in, back past where he was, home)
	if (F.AdvanceTime > 0.0f)
	{
		F.AdvanceTime -= Dt;
		if (F.AdvanceTime <= 0.0f)
		{
			F.Advance.Target = F.AdvanceNext;
			F.AdvanceTime = F.AdvanceNext != 0.0f ? 0.35f : 0.0f;
			F.AdvanceNext = 0.0f;
		}
	}
	// crowding him back: the pair go his way while it lasts
	if (F.Press > 0.0f)
	{
		F.Press -= Dt;
		B.Mid += (O.Pos - F.Pos).GetSafeNormal() * 45.0f * Dt;
	}
	if (F.Answer)
	{
		F.AnswerIn -= Dt;
		if (F.AnswerIn <= 0.0f)
		{
			if (!F.Action && F.Balance == EBalance::Steady)
			{
				Play(F, F.Answer);
			}
			F.Answer = nullptr;
		}
	}
	// first a breath after the exchange, chest heaving, the guard a little down
	if (F.BreathTime > 0.0f)
	{
		F.BreathTime -= Dt;
		F.Breath.Target = 1.0f;
		return;
	}
	F.Breath.Target = 0.0f;
	F.TestTimer -= Dt;
	if (F.TestTimer > 0.0f || F.Action || F.Answer || F.Balance != EBalance::Steady)
	{
		return;
	}
	F.TestTimer = B.Rand.FRandRange(1.5f, 3.0f) * (IsHeavy(F.Kind) ? 1.2f : F.Kind == EKind::Retiarius ? 0.85f : 1.0f);
	if (O.Action && O.Action->bStrike)
	{
		return;
	}
	// by weight (the net feint only while he has the net)
	const TArray<FMove>& List = Tests.FindChecked(F.Kind);
	auto Allowed = [&F](const FMove& M) { return F.bHasNet || M.Name != TEXT("feint net"); };
	float Sum = 0.0f;
	for (const FMove& M : List)
	{
		Sum += Allowed(M) ? M.Weight : 0.0f;
	}
	float R = B.Rand.FRand() * Sum;
	const FMove* T = nullptr;
	for (const FMove& M : List)
	{
		if (Allowed(M))
		{
			T = &M;
			R -= M.Weight;
			if (R <= 0.0f)
			{
				break;
			}
		}
	}
	if (!T)
	{
		return;
	}
	Play(F, T);
	const FString& N = T->Name;
	const bool bPress = N == TEXT("press");
	// the steps that go with it: in and out of measure, a half step in behind a probe, the press
	if (N == TEXT("feint step"))
	{
		const float In = FMath::Clamp(0.12f * B.Range, 18.0f, 40.0f);
		F.Advance.Target = In;
		F.AdvanceTime = 0.3f;
		F.AdvanceNext = -0.4f * In;
	}
	else if (bPress)
	{
		F.Press = T->Length() - 0.3f;
		F.Advance.Target = 12.0f;
		F.AdvanceTime = F.Press;
		F.AdvanceNext = 0.0f;
	}
	else if (N.StartsWith(TEXT("probe")) && B.Rand.FRand() < 0.5f)
	{
		F.Advance.Target = 10.0f;
		F.AdvanceTime = 0.4f;
		F.AdvanceNext = 0.0f;
	}
	// drawing a reaction: a flinch, a re-guard, a slip to either side; giving ground to a step in or the press,
	// matching it within his reaction time (footwork.md 5); now and then he holds and is not drawn
	if (O.Balance == EBalance::Steady && !O.Action && B.Rand.FRand() < 0.8f)
	{
		const TArray<FMove>& A = Answers.FindChecked(O.Kind);
		const float Which = B.Rand.FRand();
		O.Answer = bPress ? &A[1] : Which < 0.35f ? &A[0] : Which < 0.6f ? &A[1] : Which < 0.8f ? &A[2] : &A[3];
		O.AnswerIn = B.Rand.FRandRange(0.12f, 0.22f);
		if (bPress || O.Answer == &A[1] || N == TEXT("feint step") || N == TEXT("feint lunge"))
		{
			O.Advance.Target = -B.Rand.FRandRange(12.0f, 22.0f);
			O.AdvanceTime = bPress ? F.Press : 0.5f;
			O.AdvanceNext = 0.0f;
		}
		O.TestTimer = FMath::Max(O.TestTimer, 0.8f);     // and does not test back at once
	}
}

const AColosseumArena::FMove* AColosseumArena::Cover(EKind Kind, int32 Line, FRandomStream& Rand) const
{
	const TArray<FMove>& C = Covers.FindChecked(Kind);
	if (Rand.FRand() < 0.2f)
	{
		return &C[3];       // gives ground instead
	}
	return &C[FMath::Clamp(Line, 0, 2)];
}

// --------------------------------------------------------------------------

void AColosseumArena::BeginPlay()
{
	Super::BeginPlay();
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
	BuildMoves();

	// The four pairs and where they fight (Unreal +Y is south): the lead pair before the emperor's box, the net
	// fighter and the secutor at the west end where there is room to run, the hoplomachus and his murmillo at the
	// east end, the provocatores across the arena on the north side. All four are in the emperor's view.
	struct FPair { EKind A, B; FVector2D Home; };
	const FPair Pairs[4] = {{EKind::Murmillo, EKind::Thraex, FVector2D(0, 1050)}, {EKind::Retiarius, EKind::Secutor, FVector2D(-2350, 250)},
		{EKind::Hoplomachus, EKind::Murmillo, FVector2D(2350, 250)}, {EKind::Provocator, EKind::Provocator, FVector2D(0, -1200)}};
	for (int32 b = 0; b < 4; ++b)
	{
		FBout& B = Bouts.AddDefaulted_GetRef();
		B.Rand.Initialize(130 + 17 * b);
		B.Home = B.MidGoal = Pairs[b].Home;
		B.A = 2 * b;
		B.B = 2 * b + 1;
		const auto Pair = [](EKind X, EKind Y, EKind P, EKind Q) { return (X == P && Y == Q) || (X == Q && Y == P); };
		const EKind KA = Pairs[b].A, KB = Pairs[b].B;
		// their distance while circling: out of the trident's and the spear's reach, a sword's lunge away otherwise
		B.Range = Pair(KA, KB, EKind::Retiarius, EKind::Secutor) ? 260.0f : Pair(KA, KB, EKind::Hoplomachus, EKind::Murmillo) ? 225.0f : 160.0f;
		B.PhaseLength = B.Rand.FRandRange(2.0f, 4.0f);
		B.SinceRest = B.Rand.FRandRange(0.0f, 40.0f);
		B.OrbitRate = (b % 2 ? -1.0f : 1.0f) * B.Rand.FRandRange(0.15f, 0.3f);
	}
	Figures.SetNum(NumFigures);
	MistOn.Init(true, NumFigures);
	for (int32 Slot = 0; Slot < 4; ++Slot)
	{
		const int32 b = LineOrder[Slot];
		for (int32 s = 0; s < 2; ++s)
		{
			const FVector2D At = LinePlace(Slot, s);
			SpawnFigure(2 * b + s, s == 0 ? Pairs[b].A : Pairs[b].B, b, At, YawTo(At, ImperialBox));
		}
	}
	for (FBout& B : Bouts)
	{
		B.Mid = 0.5f * (Figures[B.A].Pos + Figures[B.B].Pos);
		B.Gap = B.GapGoal = FVector2D::Distance(Figures[B.A].Pos, Figures[B.B].Pos);
		B.Phase = EPhase::Approach;     // until the film holds them for the salute
	}
	bReady = true;
	for (const FFigure& F : Figures)
	{
		bReady &= F.Quad.IsValid();
	}
	SpawnBodies();
}

void AColosseumArena::SpawnBodies()
{
	// The ghosts' bodies: a MetaHuman body for each figure, driven by its joints and dressed in its type's kit, in a
	// faint skin (M_GhostSkin) with a thin shell of the mist round it (the GhostMH test project's variant C).
	// -ColosseumGhostBodies=0: the mist alone, as before.
	int32 bBodies = 1;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumGhostBodies="), bBodies);
	if (!bBodies)
	{
		return;
	}
	USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr, TEXT("/Game/Runtime/Gladiators/Gladiator_FullBody.Gladiator_FullBody"));
	UMaterialInterface* Skin = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/Gladiators/M_GhostSkin.M_GhostSkin"));
	if (!Mesh || !Skin)
	{
		UE_LOG(LogTemp, Warning, TEXT("Colosseum: no gladiator body or ghost skin (ue/build.sh gladiators); the mist alone"));
		return;
	}
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	for (int32 i = 0; i < Figures.Num(); ++i)
	{
		AGhostGladiator* G = GetWorld()->SpawnActor<AGhostGladiator>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
		if (!G || !G->Init(this, i, Mesh))
		{
			UE_LOG(LogTemp, Error, TEXT("Colosseum: gladiator %d not rigged"), i);
			continue;
		}
		G->Dress(Figures[i].Kind, TEXT("/Game/Runtime/Gladiators/Kit"));
		// the man and his kit: one instance each; metal and leather read denser and a shade cooler than the man
		UMaterialInstanceDynamic* BodyM = UMaterialInstanceDynamic::Create(Skin, G);
		UMaterialInstanceDynamic* KitM = UMaterialInstanceDynamic::Create(Skin, G);
		KitM->SetScalarParameterValue(TEXT("Body"), 0.48f);
		KitM->SetScalarParameterValue(TEXT("Rim"), 0.75f);
		KitM->SetScalarParameterValue(TEXT("Kit"), 1.0f);
		G->SetMaterials(BodyM, KitM);
		G->SetCustomDepth(true, i + 1);     // each figure draws only its nearest surface (M_GhostSkin)
		G->SetShown(bShown);
		SetMist(i, true, 0.06f, 0.01f);     // the thin shell
		Bodies.Add(G);
	}
	UE_LOG(LogTemp, Display, TEXT("Colosseum: %d gladiator bodies"), Bodies.Num());
}

void AColosseumArena::SpawnFigure(int32 Index, EKind Kind, int32 Bout, const FVector2D& Pos, float Yaw)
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
	Mist->SetScalarParameterValue(TEXT("Row"), float(Index));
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

	FFigure& F = Figures[Index];
	F.Kind = Kind;
	F.Bout = Bout;
	F.Quad = Quad;
	F.Mist = Mist;
	F.Pos = F.Goal = Pos;
	F.Yaw = F.GoalYaw = Yaw;
	F.Seed = 0.137f * Index;
	F.Stance = StanceOf(Kind);
	F.Base = GuardOf(Kind);
	const FPose& G = F.Base;
	F.PelvisZ.Set(G.PelvisZ); F.Lunge.Set(G.Lunge); F.Front.Set(G.Front); F.Rear.Set(G.Rear); F.Lean.Set(G.Lean); F.LeftFwd.Set(G.LeftFwd);
	F.Head.Set(G.Head); F.Kneel.Set(G.Kneel); F.Tilt.Set(G.Tilt); F.Net.Set(G.Net);
	F.R.Set(G.R); F.L.Set(G.L); F.Blade.Set(G.Blade);
	F.Shown = G;
}

void AColosseumArena::SetShown(bool bInShown)
{
	bShown = bInShown;
	for (const FFigure& F : Figures)
	{
		if (AStaticMeshActor* Q = F.Quad.Get())
		{
			Q->SetActorHiddenInGame(!bShown || !MistOn[&F - Figures.GetData()]);
		}
	}
	for (AGhostGladiator* G : Bodies)
	{
		if (G)
		{
			G->SetShown(bShown);
		}
	}
}

FVector AColosseumArena::GetFightCentre(int32 Bout) const
{
	if (Bouts.IsEmpty())
	{
		return FVector::ZeroVector;
	}
	if (Bout < 0 && bSaluting)
	{
		FVector2D C = FVector2D::ZeroVector;
		for (const FFigure& F : Figures)
		{
			C += F.Pos / float(Figures.Num());
		}
		return FVector(C, 0.0);
	}
	// where the two men actually are, not the bout's planned middle: while they walk to their place, or after a
	// shove or a knockdown has carried them off it, the planned middle can be metres away
	const FBout& B = Bouts[FMath::Clamp(Bout, 0, Bouts.Num() - 1)];
	return FVector(0.5f * (Figures[B.A].Pos + Figures[B.B].Pos), 0.0);
}

void AColosseumArena::HoldSalute(bool bInstant)
{
	bSaluting = true;
	bSaluteRaised = false;
	for (int32 Slot = 0; Slot < 4; ++Slot)
	{
		FBout& B = Bouts[LineOrder[Slot]];
		B.Phase = EPhase::Salute;
		B.PhaseTime = 0.0f;
		for (int32 s = 0; s < 2 && bInstant; ++s)
		{
			// put them in their places at once: the film starts on the line
			FFigure& F = Figures[s == 0 ? B.A : B.B];
			F.Pos = F.Goal = LinePlace(Slot, s);
			F.Vel = FVector2D::ZeroVector;
			F.Yaw = F.GoalYaw = YawTo(F.Pos, ImperialBox);
			F.bFeetKnown = false;
		}
	}
}

void AColosseumArena::StartProgramme()
{
	float Minutes = FightLength / 60.0f;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumFightMinutes="), Minutes);
	FightLength = FMath::Max(0.5f, Minutes) * 60.0f;
	// they begin in the line (BeginPlay puts them there)
	HoldSalute(false);
	Programme = EProgramme::ToLine;
	ProgrammeTime = 0.0f;
}

void AColosseumArena::TickProgramme(float Dt)
{
	if (Programme == EProgramme::Off || Bouts.IsEmpty())
	{
		return;
	}
	ProgrammeTime += Dt;
	const auto Next = [this](EProgramme P)
	{
		static const TCHAR* Names[] = {TEXT("off"), TEXT("to the line"), TEXT("greeting"), TEXT("salute"), TEXT("fights"), TEXT("end of the fights")};
		UE_LOG(LogTemp, Display, TEXT("Colosseum: games at %.1f s: %s"), Clock, Names[uint8(P)]);
		Programme = P;
		ProgrammeTime = 0.0f;
	};
	switch (Programme)
	{
	case EProgramme::ToLine:
	{
		// a walk back to the line: on to the greeting once all eight stand in their places (or after a minute)
		bool bAll = true;
		for (int32 Slot = 0; Slot < 4; ++Slot)
		{
			const FBout& B = Bouts[LineOrder[Slot]];
			bAll &= FVector2D::Distance(Figures[B.A].Pos, LinePlace(Slot, 0)) < 40.0f;
			bAll &= FVector2D::Distance(Figures[B.B].Pos, LinePlace(Slot, 1)) < 40.0f;
		}
		if (bAll || ProgrammeTime > 60.0f)
		{
			Next(EProgramme::Greeting);
		}
		break;
	}
	case EProgramme::Greeting:
		// a moment facing the box, then the weapons go up and the emperor raises his hand
		if (ProgrammeTime > 3.0f)
		{
			SetSaluteRaised(true);
			AColosseumFigure::SaluteAll(GetWorld());
			Next(EProgramme::Saluted);
		}
		break;
	case EProgramme::Saluted:
		if (ProgrammeTime > 5.0f)
		{
			StartBout();
			Next(EProgramme::Fights);
		}
		break;
	case EProgramme::Fights:
		if (ProgrammeTime > FightLength)
		{
			Next(EProgramme::Ending);
		}
		break;
	case EProgramme::Ending:
	{
		// the fights end once nobody is down or falling (a man on the sand gets up first), at most 20 s late
		bool bUp = true;
		for (const FFigure& F : Figures)
		{
			bUp &= F.Balance == EBalance::Steady || F.Balance == EBalance::Stumble;
		}
		if (bUp || ProgrammeTime > 20.0f)
		{
			HoldSalute(false);
			Next(EProgramme::ToLine);
		}
		break;
	}
	default:
		break;
	}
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

void AColosseumArena::StartBout()
{
	bSaluting = false;
	for (FBout& B : Bouts)
	{
		const FFigure& FA = Figures[B.A];
		const FFigure& FB = Figures[B.B];
		B.Mid = 0.5f * (FA.Pos + FB.Pos);
		B.Gap = B.GapGoal = FVector2D::Distance(FA.Pos, FB.Pos);
		B.Orbit = FMath::Atan2(FB.Pos.Y - FA.Pos.Y, FB.Pos.X - FA.Pos.X);
		B.Phase = EPhase::Approach;
		B.PhaseTime = 0.0f;
		// a jog to their place, there about five seconds after the call (the film's shots expect them there)
		B.ApproachSpeed = FMath::Clamp(float(FVector2D::Distance(B.Home, B.Mid)) / 4.6f, 220.0f, 520.0f);
	}
}

void AColosseumArena::ForceHit(int32 Bout)
{
	FBout& B = Bouts[FMath::Clamp(Bout, 0, Bouts.Num() - 1)];
	B.bForceHit = true;
	if (B.Phase == EPhase::Circle || B.Phase == EPhase::Break || B.Phase == EPhase::Rest)
	{
		Figures[B.A].Rest.Target = Figures[B.B].Rest.Target = 0.0f;
		StartAttack(B);
	}
}

// --------------------------------------------------------------------------
// The pairs' directors
// --------------------------------------------------------------------------

void AColosseumArena::Play(FFigure& F, const FMove* M) const
{
	F.Action = M;
	F.ActionClock = 0.0f;
}

namespace
{
	/** A move from an attack list by weight; the retiarius's net cast (first in his list) only while he has the net. */
	const AColosseumArena::FMove* Pick(const TArray<AColosseumArena::FMove>& List, bool bRetiarius, bool bHasNet, bool bMustStrike, FRandomStream& Rand)
	{
		if (bRetiarius && bHasNet)
		{
			return &List[0];
		}
		auto Allowed = [&](int32 i) { return (!bRetiarius || i > 0) && (!bMustStrike || List[i].Hit > 0.0f); };
		float Sum = 0.0f;
		for (int32 i = 0; i < List.Num(); ++i)
		{
			Sum += Allowed(i) ? List[i].Weight : 0.0f;
		}
		float R = Rand.FRand() * Sum;
		for (int32 i = 0; i < List.Num(); ++i)
		{
			if (Allowed(i) && (R -= List[i].Weight) <= 0.0f)
			{
				return &List[i];
			}
		}
		return &List.Last();
	}
}

void AColosseumArena::StartAttack(FBout& B)
{
	FFigure& FA = Figures[B.A];
	FFigure& FB = Figures[B.B];
	// who attacks: the secutor and the thraex press their fights; a retiarius still holding his net opens with it
	auto Keen = [](const FFigure& F) { return F.Kind == EKind::Secutor || F.Kind == EKind::Thraex ? 1.4f : (F.Kind == EKind::Retiarius && F.bHasNet ? 2.0f : 1.0f); };
	const float KA = Keen(FA), KB = Keen(FB);
	B.Attacker = B.Rand.FRand() * (KA + KB) < KA ? 0 : 1;
	FFigure& Att = B.Attacker == 0 ? FA : FB;
	// a forced hit (the film's cue) wants a blow that can land; a net cast counts, it is a capture
	const FMove* M = Pick(Attacks.FindChecked(Att.Kind), Att.Kind == EKind::Retiarius, Att.bHasNet, B.bForceHit, B.Rand);
	B.Next = M;
	B.MovesLeft = M->bStrike ? B.Rand.RandRange(0, 2) : 1;     // a rush, a press or a bind leads into a blow
	B.Phase = EPhase::Close;
	B.PhaseTime = 0.0f;
	B.GapGoal = M->Gap;
}

void AColosseumArena::Land(FBout& B, FFigure& Att, FFigure& Def)
{
	const FMove& M = *Att.Action;
	B.bLanded = true;
	const bool bLead = B.A == 0;
	if (M.Name == TEXT("net cast"))
	{
		const bool bOver = B.bForceHit || B.Rand.FRand() < M.Hit;
		Att.bHasNet = false;
		Att.NetTime = 0.0f;
		Att.NetFrom = World(Att, FVector(55, -10, 130));
		Att.NetOn = bOver ? 2.4f : 0.0f;
		Att.NetAt = bOver ? FVector(Def.Pos, 125.0) : FVector(Def.Pos + (Att.Pos - Def.Pos).GetSafeNormal() * 60.0f, 6.0);
		Att.Base = TwoHanded(GuardOf(EKind::Retiarius));
		Excitement = FMath::Min(1.0f, Excitement + (bOver ? 0.35f : 0.12f));
		if (bOver)
		{
			++Hits; ++B.Hits;
			B.bForceHit = false;
			Play(Def, &Covers.FindChecked(Def.Kind)[0]);      // the shield up under the net, the head down
		}
		return;
	}
	if (M.Contact && !bOldFeet && Def.Balance != EBalance::Steady)
	{
		UE_LOG(LogTemp, Display, TEXT("Colosseum: %s lands on a man off balance (%d)"), *M.Name, int32(Def.Balance));
	}
	if (M.Contact && !bOldFeet && Def.Balance == EBalance::Steady)
	{
		// contact: his body is driven (Shove); the balance model decides whether he stumbles, catches himself or
		// goes down. A knockdown (the move's Hit, or the film's cue) counts with the crowd as a hit
		FVector2D Dir = (Def.Pos - Att.Pos).GetSafeNormal();
		const bool bDown = M.Hit > 0.0f && (B.bForceHit || B.Rand.FRand() < M.Hit);
		const TArray<FMove>& DC = Covers.FindChecked(Def.Kind);
		const bool bBraced = Def.Action && Def.Action != &DC[3] && Def.Action->Name.StartsWith(TEXT("cover"));
		float Speed = M.Push * (bBraced ? 0.8f : 1.0f) * B.ForcePush;
		B.ForcePush = 1.0f;
		if (M.Contact == 2)
		{
			// the leading foot swept out towards the attacker while the shield drives him back
			FFoot& Ft = Def.Feet[0];
			Ft.From = Ft.Pos;
			Ft.To = Ft.Pos - Dir * 26.0f;
			Ft.FromYaw = Ft.ToYaw = Ft.Yaw;
			Ft.U = 0.0f;
			Ft.Dur = 0.18f;
			Ft.Arc = 2.0f;
			Ft.Kind = EStep::Adjust;
			Def.Pending = -1;
		}
		if (M.Contact == 3)
		{
			Dir = (Dir + Flat(RightOf(Att.Yaw)) * 0.8f).GetSafeNormal();     // across the hip
		}
		Shove(Def, Dir, bDown ? FMath::Max(Speed, 240.0f) : Speed, bDown);
		UE_LOG(LogTemp, Display, TEXT("Colosseum: %s lands, %.0f cm/s%s%s"), *M.Name, bDown ? FMath::Max(Speed, 240.0f) : Speed, bBraced ? TEXT(", braced") : TEXT(""), bDown ? TEXT(", down") : TEXT(""));
		// and the man who shoves is checked a little by it
		Att.BodyVel -= Dir * (0.15f * Speed);
		if (bDown)
		{
			B.bForceHit = false;
			Def.bFallCounted = true;
			++Def.Wounds;
			++Hits; ++B.Hits;
			Excitement = FMath::Min(1.0f, Excitement + (bLead ? 0.55f : 0.35f));
			if (bLead || WaveStrength < 0.5f)
			{
				WaveStrength = 1.0f;
				WaveAngle = FMath::Atan2(Dir.Y, Dir.X);
			}
		}
		else
		{
			++Clashes; ++B.Clashes;
			Excitement = FMath::Min(1.0f, Excitement + (bLead ? 0.08f : 0.04f));
		}
		return;
	}
	const bool bHit = M.Hit > 0.0f && (B.bForceHit || B.Rand.FRand() < M.Hit);
	const FVector2D Push = (Def.Pos - Att.Pos).GetSafeNormal();
	const TArray<FMove>& DefCovers = Covers.FindChecked(Def.Kind);
	if (bHit)
	{
		// a hit: the crowd rises, and a wave runs round the cavea from the side the blow was struck towards
		B.bForceHit = false;
		Def.Recoil.Target = 1.0f;
		++Def.Wounds;
		++Hits; ++B.Hits;
		Excitement = FMath::Min(1.0f, Excitement + (bLead ? 0.55f : 0.35f));
		if (bLead || WaveStrength < 0.5f)
		{
			WaveStrength = 1.0f;
			WaveAngle = FMath::Atan2(Push.Y, Push.X);
		}
		B.Phase = EPhase::Break;
		B.PhaseTime = 0.0f;
		B.PhaseLength = B.Rand.FRandRange(2.5f, 3.5f);
		B.MovesLeft = 0;
		Def.Action = nullptr;
	}
	else if (Def.Action && Def.Action != &DefCovers[3] && !(Def.Kind == EKind::Retiarius && Def.Action == &DefCovers[4]))
	{
		++Clashes; ++B.Clashes;                                 // caught on the shield (or the shaft)
		Excitement = FMath::Min(1.0f, Excitement + (bLead ? 0.06f : 0.03f));
		if (M.Name.Contains(TEXT("shield")) || M.Name == TEXT("lower edge"))
		{
			Def.Recoil.Target = 0.45f;              // knocked back a little
		}
	}
}

void AColosseumArena::DirectBout(FBout& B, float Dt)
{
	B.PhaseTime += Dt;
	B.SinceRest += Dt;
	FFigure& FA = Figures[B.A];
	FFigure& FB = Figures[B.B];
	FFigure* Fig[2] = {&FA, &FB};
	float Speed = 170.0f;

	if (B.Phase == EPhase::Salute)
	{
		// in the line before the box, facing it; on the cue the weapons go up (Tick holds them in their places)
		for (FFigure* F : Fig)
		{
			// facing the way they go until the last metre or so, then the box
			F->GoalYaw = FVector2D::Distance(F->Pos, F->Goal) > 120.0f ? YawTo(F->Pos, F->Goal) : YawTo(F->Pos, ImperialBox);
			F->Salute.Target = bSaluteRaised ? 1.0f : 0.25f;
			// back to the line from the far end of the arena at a jog (the walk's short steps hold the body to
			// under half a metre a second), slowing to a walk for the last metre
			F->MaxSpeed = FMath::Clamp(90.0f + 1.4f * float(FVector2D::Distance(F->Pos, F->Goal)), 120.0f, 320.0f);
		}
		B.Mid = 0.5f * (FA.Pos + FB.Pos);
		return;
	}
	for (FFigure* F : Fig)
	{
		F->Salute.Target = 0.0f;
	}

	FA.Opp = B.B;
	FB.Opp = B.A;
	FFigure& Att = B.Attacker == 0 ? FA : FB;
	FFigure& Def = B.Attacker == 0 ? FB : FA;
	const TArray<FMove>& DefCovers = Covers.FindChecked(Def.Kind);
	for (FFigure* F : Fig)
	{
		if (F->Balance == EBalance::Falling && !F->bFallCounted)
		{
			// a fall the shove did not mean: the crowd counts it too
			F->bFallCounted = true;
			++F->Wounds;
			++Hits; ++B.Hits;
			Excitement = FMath::Min(1.0f, Excitement + (B.A == 0 ? 0.45f : 0.3f));
		}
	}
	const bool bOffBalance = FA.Balance != EBalance::Steady || FB.Balance != EBalance::Steady || FA.PushVel.Size() > 20.0f || FB.PushVel.Size() > 20.0f;
	if (!bOldFeet && bOffBalance)
	{
		// the director follows where they are, rather than pulling them back to their places
		B.Mid = 0.5f * (FA.Pos + FB.Pos);
		B.Gap = FVector2D::Distance(FA.Pos, FB.Pos);
		B.Orbit = FMath::Atan2(FB.Pos.Y - FA.Pos.Y, FB.Pos.X - FA.Pos.X);
	}
	FFigure* Fallen = FA.Balance >= EBalance::Falling ? &FA : FB.Balance >= EBalance::Falling ? &FB : nullptr;
	if (!bOldFeet && Fallen && B.Phase != EPhase::Over && B.Phase != EPhase::Appeal && (B.Phase != EPhase::Attack || !Att.Action || Fallen == &Att))
	{
		// a man down: the other steps in and stands over him
		B.Attacker = Fallen == &FA ? 1 : 0;
		FFigure& Over = Fallen == &FA ? FB : FA;
		Over.Action = &Reacts.FindChecked(Over.Kind)[4];
		Over.ActionClock = 0.0f;
		B.Phase = EPhase::Over;
		B.PhaseTime = 0.0f;
		B.PhaseLength = B.Rand.FRandRange(1.0f, 2.0f);   // lying still before rising (footwork.md 6.6: 0.5-2 s)
	}
	switch (B.Phase)
	{
	case EPhase::Over:
	{
		FFigure& Down = B.Attacker == 0 ? FB : FA;
		FFigure& Up_ = B.Attacker == 0 ? FA : FB;
		B.GapGoal = 82.0f;
		Speed = 120.0f;
		if (Down.Balance == EBalance::Down && B.PhaseTime > 0.95f + B.PhaseLength)
		{
			const TArray<FMove>& DR = Reacts.FindChecked(Down.Kind);
			if (Down.Wounds >= 2 && B.Rand.FRand() < 0.7f)
			{
				// beaten: up only to a knee, a finger raised to the box (the appeal)
				Down.Action = &DR[3];
				Down.ActionClock = 0.0f;
				Down.Balance = EBalance::Rising;
				Down.BalanceTime = 0.0f;
				Down.Appeal.Target = 1.0f;
				Up_.Action = nullptr;
				Up_.Rest.Target = 1.0f;
				B.Phase = EPhase::Appeal;
				B.PhaseTime = 0.0f;
				B.PhaseLength = B.Rand.FRandRange(7.0f, 9.0f);
				Excitement = FMath::Min(1.0f, Excitement + 0.3f);
			}
			else
			{
				Down.Action = &DR[2];
				Down.ActionClock = 0.0f;
				Down.Balance = EBalance::Rising;
				Down.BalanceTime = 0.0f;
				B.PhaseTime = -100.0f;       // now waiting for him to be up
			}
		}
		if (Down.Balance == EBalance::Steady)
		{
			// he is up: the other gives him room, and they go on
			Up_.Action = nullptr;
			B.Phase = EPhase::Break;
			B.PhaseTime = 0.0f;
			B.PhaseLength = B.Rand.FRandRange(1.5f, 2.5f);
		}
		break;
	}
	case EPhase::Approach:
	{
		// side by side to their part of the arena, then turn to face each other
		const FVector2D To = B.Home - B.Mid;
		const float D = To.Size();
		// the planned middle leads the two men, but by no more than a stride or two: it waits if their feet fall behind
		const float Ahead = float(FVector2D::Distance(B.Mid, 0.5f * (FA.Pos + FB.Pos)));
		const float Jog = bOldFeet ? 140.0f : FMath::Min(B.ApproachSpeed * FMath::Clamp(0.3f + B.PhaseTime / 0.8f, 0.3f, 1.0f), 90.0f + 1.4f * D);
		if (bOldFeet || Ahead < 150.0f)
		{
			B.Mid += To.GetSafeNormal() * FMath::Min(D, Jog * Dt);
		}
		const float Walk = FMath::Atan2(To.Y, To.X);
		const float Want = D > 150.0f ? Walk + UE_HALF_PI : B.Orbit;
		B.Orbit += FMath::FindDeltaAngleRadians(B.Orbit, Want) * (1.0f - FMath::Exp(-Dt * 1.5f));
		B.GapGoal = D > 150.0f ? 180.0f : B.Range;
		Speed = bOldFeet ? 190.0f : 1.15f * B.ApproachSpeed + 40.0f;
		if (D < 40.0f)
		{
			B.Phase = EPhase::Circle;
			B.PhaseTime = 0.0f;
			B.PhaseLength = B.Rand.FRandRange(1.5f, 3.5f);
		}
		break;
	}
	case EPhase::Circle:
	{
		// round each other at their range, edging in and out; the secutor presses his net fighter, who gives ground
		if (bOldFeet)
		{
			B.Orbit += B.OrbitRate * Dt;
			B.GapGoal = B.Range + 22.0f * FMath::Sin(B.PhaseTime * 1.3f + B.A);
		}
		else
		{
			// in half steps in and out of their range, now and then a quick circling step to take the angle, each
			// testing the other (TestOpponent)
			B.Burst *= FMath::Exp(-Dt / 0.5f);
			B.Orbit += (B.OrbitRate + B.Burst) * Dt;
			B.GapTimer -= Dt;
			if (B.GapTimer <= 0.0f)
			{
				B.GapTimer = B.Rand.FRandRange(0.8f, 1.6f);
				B.GapGoal = B.Range * (1.0f + B.Rand.FRandRange(-0.12f, 0.15f));
				if (B.Rand.FRand() < 0.35f)
				{
					B.Burst = B.Rand.FRandRange(0.35f, 0.6f) * (B.Rand.FRand() < 0.5f ? -1.0f : 1.0f) * FMath::Clamp(200.0f / B.Range, 0.6f, 1.4f);
				}
			}
			TestOpponent(B, FA, FB, Dt);
			TestOpponent(B, FB, FA, Dt);
		}
		if ((FA.Kind == EKind::Retiarius) != (FB.Kind == EKind::Retiarius))
		{
			const FFigure& Ret = FA.Kind == EKind::Retiarius ? FA : FB;
			const FFigure& Sec = FA.Kind == EKind::Retiarius ? FB : FA;
			B.Mid += (Ret.Pos - Sec.Pos).GetSafeNormal() * 35.0f * Dt;
		}
		if (B.SinceRest > 75.0f && !B.bForceHit)
		{
			B.Phase = EPhase::Rest;            // a pause, weapons lowered, every minute or so
			B.PhaseTime = 0.0f;
			B.PhaseLength = B.Rand.FRandRange(6.0f, 9.0f);
			B.SinceRest = 0.0f;
		}
		else if (B.PhaseTime > B.PhaseLength || B.bForceHit)
		{
			StartAttack(B);
		}
		break;
	}
	case EPhase::Close:
		// the attacker steps in (or back) to the distance his move is made from
		Speed = 200.0f;
		if (FMath::Abs(B.Gap - B.Next->Gap) < 15.0f || B.PhaseTime > 1.2f)
		{
			Play(Att, B.Next);
			B.bLanded = false;
			B.Phase = EPhase::Attack;
			B.PhaseTime = 0.0f;
			if (B.Next->bStrike || B.Next->Name == TEXT("net cast"))
			{
				// the defender reads it: his cover is up as the blow arrives
				const FMove* C = (Def.Kind == EKind::Retiarius && Def.bHasNet) ? &DefCovers[4] : Cover(Def.Kind, B.Next->Line, B.Rand);
				Def.Action = C;
				Def.ActionClock = -FMath::Max(0.0f, B.Next->Impact - C->Impact);
			}
		}
		break;
	case EPhase::Attack:
	{
		const FMove* M = Att.Action;
		if (!M)
		{
			// the move is over: chain another, counter, or back to circling (fighting.md: 70% break apart)
			if (B.MovesLeft > 0)
			{
				--B.MovesLeft;
				B.Next = Pick(Attacks.FindChecked(Att.Kind), Att.Kind == EKind::Retiarius, false, true, B.Rand);
				B.GapGoal = B.Next->Gap;
				B.Phase = EPhase::Close;
				B.PhaseTime = 0.0f;
			}
			else if (B.Rand.FRand() < 0.3f)
			{
				B.Attacker = 1 - B.Attacker;      // a counter
				FFigure& NewAtt = B.Attacker == 0 ? FA : FB;
				B.Next = Pick(Attacks.FindChecked(NewAtt.Kind), NewAtt.Kind == EKind::Retiarius, NewAtt.bHasNet, false, B.Rand);
				B.MovesLeft = 0;
				B.GapGoal = B.Next->Gap;
				B.Phase = EPhase::Close;
				B.PhaseTime = 0.0f;
			}
			else
			{
				B.Phase = EPhase::Circle;
				B.PhaseTime = 0.0f;
				B.PhaseLength = B.Rand.FRandRange(2.5f, 6.0f);
				B.OrbitRate = B.Rand.FRandRange(0.15f, 0.35f) * (B.Rand.FRand() < 0.5f ? -1.0f : 1.0f);
			}
			break;
		}
		// the gap follows the move: a press or a rush closes it, the defender's step back opens it
		const float U = FMath::Clamp(Att.ActionClock / FMath::Max(M->Length(), 0.01f), 0.0f, 1.0f);
		B.GapGoal = M->Gap - M->Close * Smooth(U);
		if (Def.Action == &DefCovers[3] || (Def.Kind == EKind::Retiarius && Def.Action == &DefCovers[4]))
		{
			B.GapGoal += 35.0f * Smooth(Def.ActionClock / 0.4f);
		}
		Speed = M->Name == TEXT("rush") ? 300.0f : 220.0f;
		if (!B.bLanded && Att.ActionClock >= M->Impact)
		{
			Land(B, Att, Def);
		}
		break;
	}
	case EPhase::Break:
		B.GapGoal = B.Range + 90.0f;
		if (!bOldFeet)
		{
			TestOpponent(B, FA, FB, Dt);
			TestOpponent(B, FB, FA, Dt);
		}
		if (B.PhaseTime > B.PhaseLength)
		{
			FFigure& Hurt = FA.Wounds >= FB.Wounds ? FA : FB;
			if (Hurt.Wounds >= 2 && B.Rand.FRand() < 0.7f)
			{
				// ad digitum: the beaten man lowers his weapon, drops to a knee and raises a finger to the box
				B.Phase = EPhase::Appeal;
				B.PhaseTime = 0.0f;
				B.PhaseLength = B.Rand.FRandRange(7.0f, 9.0f);
				Hurt.Appeal.Target = 1.0f;
				(&Hurt == &FA ? FB : FA).Rest.Target = 1.0f;
				Excitement = FMath::Min(1.0f, Excitement + 0.3f);
			}
			else
			{
				B.Phase = EPhase::Circle;
				B.PhaseTime = 0.0f;
				B.PhaseLength = B.Rand.FRandRange(2.0f, 4.0f);
			}
		}
		break;
	case EPhase::Appeal:
		B.GapGoal = B.Range + 80.0f;
		for (FFigure* F : Fig)
		{
			F->GoalYaw = YawTo(F->Pos, ImperialBox);
		}
		if (B.PhaseTime > B.PhaseLength)
		{
			// missio: he is spared; both take up their guard again for the next bout
			for (FFigure* F : Fig)
			{
				F->Appeal.Target = F->Rest.Target = 0.0f;
				F->Wounds = 0;
				if (F->Balance != EBalance::Steady)
				{
					F->Action = nullptr;
					F->Balance = EBalance::Steady;
				}
			}
			B.Phase = EPhase::Circle;
			B.PhaseTime = 0.0f;
			B.PhaseLength = 3.0f;
		}
		break;
	case EPhase::Rest:
		B.GapGoal = B.Range + 60.0f;
		FA.Rest.Target = FB.Rest.Target = 1.0f;
		if (B.PhaseTime > B.PhaseLength || B.bForceHit)
		{
			FA.Rest.Target = FB.Rest.Target = 0.0f;
			B.Phase = EPhase::Circle;
			B.PhaseTime = 0.0f;
			B.PhaseLength = 1.5f;
		}
		break;
	default:
		break;
	}

	// the pair wander about their part of the arena while circling
	B.MidTimer -= Dt;
	if (B.MidTimer <= 0.0f)
	{
		B.MidTimer = B.Rand.FRandRange(10.0f, 16.0f);
		const float A = B.Rand.FRandRange(0.0f, UE_TWO_PI);
		B.MidGoal = B.Home + FVector2D(FMath::Cos(A), FMath::Sin(A)) * (bOldFeet ? 420.0f : 220.0f) * FMath::Sqrt(B.Rand.FRand());
	}
	if (B.Phase == EPhase::Circle || B.Phase == EPhase::Rest)
	{
		const FVector2D To = B.MidGoal - B.Mid;
		B.Mid += To.GetSafeNormal() * FMath::Min(float(To.Size()), 25.0f * Dt);
	}
	if (!bOldFeet && B.Phase != EPhase::Approach && B.Phase != EPhase::Salute)
	{
		// they fight in their part of the arena: an exchange, a chase or a shove that has carried the middle more
		// than 2.5 m off it is drawn back (the men follow the middle)
		const FVector2D Off = B.Mid - B.Home;
		const float Far = float(Off.Size());
		if (Far > 250.0f)
		{
			B.Mid -= Off / Far * FMath::Min(Far - 250.0f, 70.0f * Dt);
		}
	}

	// the gap: in an exchange the attacker steps and the defender holds or gives ground; otherwise both move
	const float Before = B.Gap;
	B.Gap += (B.GapGoal - B.Gap) * (1.0f - FMath::Exp(-Dt * 4.0f));
	if (!bOldFeet)
	{
		B.Gap = FMath::Max(B.Gap, B.Phase == EPhase::Over ? 70.0f : 46.0f);   // bodies and shields kept apart
	}
	const FVector2D Line(FMath::Cos(B.Orbit), FMath::Sin(B.Orbit));
	if (B.Phase == EPhase::Close || B.Phase == EPhase::Attack)
	{
		B.Mid += Line * ((B.Attacker == 0 ? 0.5f : -0.5f) * (Before - B.Gap));
	}
	// each man's own half steps (TestOpponent) on the pair's gap, between the exchanges only, and never closer than
	// 95 cm pelvis to pelvis; a breath after every exchange
	float Adv[2] = {0.0f, 0.0f};
	if (!bOldFeet)
	{
		const bool bTesting = B.Phase == EPhase::Circle || B.Phase == EPhase::Break;
		const bool bAfter = bTesting && (B.Was == EPhase::Attack || B.Was == EPhase::Over || B.Was == EPhase::Close);
		B.Was = B.Phase;
		float Ahead = 0.0f;
		for (int32 i = 0; i < 2; ++i)
		{
			FFigure& F = *Fig[i];
			if (bAfter)
			{
				F.BreathTime = B.Rand.FRandRange(1.2f, 2.2f);
			}
			if (!bTesting)
			{
				F.Advance.Target = 0.0f;
				F.AdvanceTime = F.Press = F.BreathTime = 0.0f;
				F.Answer = nullptr;
				F.Breath.Target = 0.0f;
			}
			F.Advance.Step(Dt, 0.12f);
			Adv[i] = F.Advance.Value;
			Ahead += FMath::Max(Adv[i], 0.0f);
		}
		const float Room = FMath::Max(B.Gap - 95.0f, 0.0f);
		if (Ahead > Room)
		{
			for (float& A : Adv)
			{
				A = A > 0.0f ? A * Room / Ahead : A;
			}
		}
	}
	FA.Goal = B.Mid - Line * (B.Gap * 0.5f - Adv[0]);
	FB.Goal = B.Mid + Line * (B.Gap * 0.5f - Adv[1]);
	if (!bOldFeet && B.Phase == EPhase::Over)
	{
		FFigure& Down = B.Attacker == 0 ? FB : FA;
		FFigure& Up_ = B.Attacker == 0 ? FA : FB;
		Up_.Goal = Down.Pos + (Up_.Pos - Down.Pos).GetSafeNormal() * B.Gap;
	}
	for (FFigure* F : Fig)
	{
		F->MaxSpeed = Speed;
	}
	if (B.Phase != EPhase::Appeal)
	{
		const bool bWalking = B.Phase == EPhase::Approach && FVector2D::Distance(B.Home, B.Mid) > 150.0f;
		const float Heading = YawTo(B.Mid, B.Home);
		FA.GoalYaw = bWalking ? Heading : YawTo(FA.Pos, FB.Pos);
		FB.GoalYaw = bWalking ? Heading : YawTo(FB.Pos, FA.Pos);
	}
}

// --------------------------------------------------------------------------
// Posing
// --------------------------------------------------------------------------

FVector AColosseumArena::World(const FFigure& F, const FVector& Local) const
{
	return FVector(F.Pos, 0.0) + Fwd(F.Yaw) * Local.X - RightOf(F.Yaw) * Local.Y + Up * Local.Z;
}

void AColosseumArena::Animate(FFigure& F, float Dt) const
{
	FPose T = F.Base;
	float HipAhead = 0.0f;
	if (F.Action)
	{
		F.ActionClock += Dt;
		if (F.ActionClock >= 0.0f)
		{
			// a relative move (a feint, a probe, an answer) is played on top of the guard he holds
			const FMove* A = F.Action;
			auto At = [&F, A](float Time) { const FPose P = A->Sample(Time); return A->bRelative && A->Keys.Num() ? Relative(F.Base, P, A->Keys[0].Value) : P; };
			T = At(F.ActionClock);
			if (!bOldFeet)
			{
				// the kinetic chain (reference/footwork.md): legs and pelvis 80 ms ahead of the arm, the hips' turn
				// 60 ms ahead; the hand keeps the move's timing, so a blow still lands at its Impact
				const float Len = A->Length();
				const FPose Legs = At(FMath::Min(F.ActionClock + 0.08f, Len));
				T.Rear = Legs.Rear; T.Lunge = Legs.Lunge; T.PelvisZ = Legs.PelvisZ;
				// the lead foot: with the legs in a push (the punch chain), 60 ms after the hand in a thrust (the fencer's
				// hand leads the foot, footwork.md 2.5)
				T.Front = A->Contact ? Legs.Front : At(FMath::Max(F.ActionClock - 0.06f, 0.0f)).Front;
				HipAhead = At(FMath::Min(F.ActionClock + 0.06f, Len)).LeftFwd - T.LeftFwd;
			}
		}
		if (F.ActionClock > F.Action->Length())
		{
			F.Action = nullptr;
		}
	}
	F.Recoil.Step(Dt, 0.12f);
	if (F.Recoil.Target > 0.0f && F.Recoil.Value > 0.85f * F.Recoil.Target)
	{
		F.Recoil.Target = 0.0f;
	}
	F.Salute.Step(Dt, 0.35f);
	F.Appeal.Step(Dt, 0.45f);
	F.Rest.Step(Dt, 0.6f);

	// a pause: upright, the shield and weapon lowered, breathing hard
	if (F.Rest.Value > 0.01f)
	{
		FPose P = T;
		P.PelvisZ += 9.0f; P.Lean -= 8.0f; P.L.Z -= 18.0f; P.L.X -= 8.0f; P.R.Z -= 12.0f; P.R.X -= 5.0f; P.Tilt = 0.0f;
		P.Blade = FVector(0.8, 0.0, -0.6);
		T = T.Lerp(P, FMath::Clamp(F.Rest.Value, 0.0f, 1.0f));
	}
	// the salute to the emperor: upright, feet together; at 0.25 to attention with weapons down, at 1 weapons up
	if (F.Salute.Value > 0.01f)
	{
		FPose P = T;
		P.PelvisZ = 92.0f; P.Lean = 3.0f; P.LeftFwd = 0.0f; P.Head = -8.0f; P.Lunge = 0.0f; P.Front = P.Rear = 0.0f; P.Tilt = 0.0f;
		P.L = FVector(18, 18, 95);
		FPose Attention = P;
		if (F.Kind == EKind::Retiarius)
		{
			P.R = FVector(10, -28, 85); P.L = FVector(25, 22, 200); P.Blade = FVector(0.1, 0, 1);   // the trident raised
			Attention.R = P.R; Attention.L = FVector(20, 22, 100); Attention.Blade = FVector(0.1, 0, 1);
		}
		else
		{
			P.R = FVector(14, -26, 198); P.Blade = FVector(0.25, 0, 1);
			Attention.R = FVector(10, -24, 88); Attention.Blade = FVector(0.6, 0, -0.8);
		}
		const float S = FMath::Clamp(F.Salute.Value, 0.0f, 1.0f);
		const FPose Stand = Attention.Lerp(P, Smooth((S - 0.25f) / 0.75f));
		T = T.Lerp(Stand, FMath::Min(1.0f, S * 4.0f));
	}
	// ad digitum: down on the right knee, the weapon pointing at the ground, the left hand raised with one finger
	if (F.Appeal.Value > 0.01f)
	{
		FPose P = T;
		P.Kneel = 1.0f; P.PelvisZ = 52.0f; P.Lean = 6.0f; P.LeftFwd = 10.0f; P.Head = -12.0f; P.Lunge = 0.0f; P.Front = 10.0f; P.Rear = -25.0f;
		P.R = FVector(30, -28, 45); P.Blade = FVector(0.3, 0, -1);
		P.L = FVector(14, 22, 168);
		T = T.Lerp(P, FMath::Clamp(F.Appeal.Value, 0.0f, 1.0f));
	}
	// a blow received: the trunk thrown back, the guard knocked open
	{
		const float K = F.Recoil.Value;
		T.Lean -= 22.0f * K; T.PelvisZ -= 6.0f * K; T.Head -= 12.0f * K; T.Lunge -= 14.0f * K; T.L.X -= 12.0f * K; T.L.Y += 6.0f * K;
	}
	// alive under it all (the user's note on the 44-74 s clip: not glued to the ground, the bodies flexible): the
	// weight rocking from foot to foot with the pelvis carried over it, dips in level and the rise out of them, the
	// feet set down again a little forward or back, hips and shoulders turning against each other, the trunk bending
	// and the head never still, the guard working; breathing, hard after an exchange. Less of it in a move, a pause,
	// a run; none in the salute, an appeal or a fall.
	float Twist = 0.0f;
	if (bOldFeet)
	{
		const float Ph = Clock + F.Seed * 7.0f;
		const float Breath = FMath::Sin(UE_TWO_PI * Ph / 2.3f);
		const float Sway = FMath::Sin(UE_TWO_PI * (Ph / 3.4f + F.Seed));
		const float Busy = F.Action ? 0.3f : 1.0f;
		T.PelvisZ += 0.8f * Breath * Busy;
		T.Lunge += 3.5f * Sway * Busy;
		T.Lean += 1.2f * Sway * Busy;
		T.R += FVector(2.0f * FMath::Sin(Ph * 1.7f), 1.5f * FMath::Cos(Ph * 1.3f), 1.5f * Breath) * Busy;
		T.L += FVector(1.5f * FMath::Sin(Ph * 1.1f + 1.0f), 1.0f * FMath::Cos(Ph * 0.9f), 1.2f * Breath) * Busy;
		T.Head += 2.0f * FMath::Sin(Ph * 0.8f) * Busy;
	}
	else
	{
		const float Ph = Clock + F.Seed * 7.0f;
		auto Wave = [Ph](float Hz, float Phase) { return FMath::Sin(UE_TWO_PI * Hz * Ph + Phase); };
		// the heavy shields work the knees and the weight; the light men bounce (footwork.md 2.4)
		const float K = IsHeavy(F.Kind) ? 0.65f : F.Kind == EKind::Retiarius ? 1.0f : 0.85f;
		const float LiveWant = (F.Balance == EBalance::Steady ? 1.0f : 0.0f) * FMath::Clamp(1.0f - 1.5f * FMath::Max(F.Salute.Value, F.Appeal.Value), 0.0f, 1.0f)
			* (1.0f - 0.7f * FMath::Clamp(F.Rest.Value, 0.0f, 1.0f)) * (F.bGait ? 0.35f : 1.0f) * (1.0f - FMath::Clamp(T.Kneel, 0.0f, 1.0f));
		F.Live += (LiveWant - F.Live) * (1.0f - FMath::Exp(-Dt / 0.3f));
		const float Live = F.Live;
		const float Busy = Live * (F.Action ? 0.35f : 1.0f);
		// every second or so: a new level, and the feet set down a little forward or back (2.8, the micro-adjustments)
		F.LiveTimer -= Dt;
		if (F.LiveTimer <= 0.0f)
		{
			const float H1 = Hash01(Clock * 1.37f + F.Seed * 11.0f), H2 = Hash01(Clock * 2.11f + F.Seed * 5.0f), H3 = Hash01(Clock * 0.73f + F.Seed * 23.0f);
			F.LiveTimer = FMath::Lerp(0.7f, 1.8f, H1) * (IsHeavy(F.Kind) ? 1.3f : 1.0f);
			static const float Levels[4] = {0.0f, -2.5f, -4.5f, -7.0f};
			F.Level.Target = Levels[FMath::Min(int32(H2 * 4.0f), 3)] * K;
			F.ShuffleFront = FMath::Lerp(-3.0f, 8.0f, H3) * K;
			F.ShuffleRear = FMath::Lerp(-7.0f, 3.0f, H2) * K;
		}
		F.Level.Step(Dt, 0.3f);
		// the weight from foot to foot (pelvis and trunk over the foot that takes it), the hips against the shoulders
		F.Shift.Target = FMath::Clamp(0.5f * Wave(0.42f, 0.0f) + 0.25f * Wave(0.9f, 1.3f), -1.0f, 1.0f) * Busy;
		F.Shift.Step(Dt, 0.12f);
		const float Sh = F.Shift.Value;
		F.Sway.Target = (-0.3f * F.Stance.Wide * Sh + 2.5f * Wave(0.23f, 0.4f)) * K * Busy;
		F.Sway.Step(Dt, 0.15f);
		Twist = 5.0f * K * Wave(0.42f, 1.57f) * Busy;
		F.Hop = 0.5f - 0.5f * FMath::Cos(UE_TWO_PI * F.Stance.BounceHz * (Clock + F.Seed * 3.0f));
		// the breath: easy, or hard and quick after an exchange and in a pause, the chest lifting, the guard sagging
		F.Breath.Step(Dt, 0.5f);
		const float Blow = FMath::Clamp(FMath::Max(F.Breath.Value, 0.8f * F.Rest.Value), 0.0f, 1.0f);
		const float In = FMath::Lerp(FMath::Sin(UE_TWO_PI * Ph / 2.3f), FMath::Sin(UE_TWO_PI * Ph / 1.4f), Blow);
		const float BreathLive = FMath::Max(Live, 0.5f * F.Rest.Value);
		T.PelvisZ += (0.8f + 1.0f * Blow) * In * BreathLive + F.Level.Value * Busy;
		T.Lunge += 8.0f * K * Sh * Busy;
		T.Lean += (3.5f * Sh + 1.5f * Wave(0.27f, 0.0f)) * K * Busy - 2.5f * Blow * In * BreathLive;
		T.LeftFwd += Twist;
		T.Side += 2.5f * K * Wave(0.31f, 0.7f) * Busy;
		T.Head += (3.0f * Wave(0.5f, 0.0f) + 1.5f * Wave(1.3f, 2.0f)) * Busy - 2.0f * Blow * In * BreathLive;
		const FVector Heave = Up * ((1.5f + 2.5f * Blow) * In - 6.0f * Blow) * BreathLive;
		T.R += FVector(4.0f * Wave(0.65f, 0.0f), 3.0f * Wave(0.45f, 1.6f), 3.0f * Wave(0.8f, 1.0f)) * (K * Busy) + Heave;
		T.L += FVector(3.0f * Wave(0.4f, 1.0f), 2.0f * Wave(0.35f, 2.6f), 2.5f * Wave(0.55f, 0.0f)) * (K * Busy) + Heave;
		T.Blade += FVector(0.0f, 0.07f * Wave(0.7f, 0.0f), 0.07f * Wave(0.5f, 2.0f)) * Busy;
		T.Tilt += 3.0f * Wave(0.45f, 0.0f) * Busy;
		if (!F.bGait)
		{
			T.Front += F.ShuffleFront * Live;
			T.Rear += F.ShuffleRear * Live;
		}
	}
	F.Target = T;
	F.HipTurn.Target = 0.5f * (T.LeftFwd + HipAhead) - 1.5f * Twist;

	// the springs: the hands quickest, the trunk slower, the head slowest, so the body follows through
	F.PelvisZ.Target = T.PelvisZ; F.Lunge.Target = T.Lunge; F.Front.Target = T.Front; F.Rear.Target = T.Rear; F.Lean.Target = T.Lean;
	F.LeftFwd.Target = T.LeftFwd; F.Head.Target = T.Head; F.Kneel.Target = T.Kneel; F.Tilt.Target = T.Tilt; F.Net.Target = T.Net; F.Side.Target = T.Side;
	F.R.Aim(T.R); F.L.Aim(T.L); F.Blade.Aim(T.Blade);
	F.PelvisZ.Step(Dt, 0.09f); F.Lunge.Step(Dt, 0.08f); F.Lean.Step(Dt, 0.10f); F.LeftFwd.Step(Dt, 0.09f); F.Kneel.Step(Dt, 0.15f);
	F.Front.Step(Dt, 0.05f); F.Rear.Step(Dt, 0.05f); F.Head.Step(Dt, 0.14f); F.Tilt.Step(Dt, 0.07f); F.Net.Step(Dt, 0.05f); F.Side.Step(Dt, 0.10f);
	F.R.Step(Dt, 0.045f); F.L.Step(Dt, 0.065f); F.Blade.Step(Dt, 0.05f);
	FPose& S = F.Shown;
	S.PelvisZ = F.PelvisZ.Value; S.Lunge = F.Lunge.Value; S.Front = F.Front.Value; S.Rear = F.Rear.Value; S.Lean = F.Lean.Value;
	S.LeftFwd = F.LeftFwd.Value; S.Head = F.Head.Value; S.Kneel = FMath::Clamp(F.Kneel.Value, 0.0f, 1.0f); S.Tilt = F.Tilt.Value; S.Net = F.Net.Value; S.Side = F.Side.Value;
	S.R = F.R.Get(); S.L = F.L.Get();
	if (bOldFeet || S.Blade.IsNearlyZero())
	{
		S.Blade = F.Blade.Get().GetSafeNormal();
	}
	else
	{
		// the weapon turns as a direction (an eased vector through its reversal would swing past zero and spin):
		// eased 50 ms towards the pose's, no faster than 450 degrees a second
		const FVector Want = T.Blade.GetSafeNormal();
		const float Ang = FMath::Acos(FMath::Clamp(float(FVector::DotProduct(S.Blade, Want)), -1.0f, 1.0f));
		if (Ang > 1e-4f && !Want.IsNearlyZero())
		{
			const float Go = FMath::Min(Ang * (1.0f - FMath::Exp(-Dt / 0.05f)), FMath::DegreesToRadians(450.0f) * Dt);
			FVector Axis = FVector::CrossProduct(S.Blade, Want);
			if (Axis.IsNearlyZero())
			{
				Axis = FVector::CrossProduct(S.Blade, Up).IsNearlyZero() ? FVector(0, 1, 0) : FVector::CrossProduct(S.Blade, Up);
			}
			S.Blade = FQuat(Axis.GetSafeNormal(), Go).RotateVector(S.Blade).GetSafeNormal();
		}
	}

	// the thrown net: it flies for 0.45 s, hangs over the other while he is netted, then lies on the sand;
	// after 40 s the retiarius has gathered it again
	if (!F.bHasNet)
	{
		F.NetTime += Dt;
		if (F.NetOn > 0.0f)
		{
			F.NetOn -= Dt;
			for (const FFigure& O : Figures)
			{
				if (O.Bout == F.Bout && &O != &F)
				{
					F.NetAt = FVector(O.Pos, F.NetOn > 0.0f ? 125.0 : 6.0);
				}
			}
		}
		if (F.NetTime > 40.0f && !F.Action)
		{
			F.bHasNet = true;
			F.Base = GuardOf(EKind::Retiarius);
		}
	}
}

void AColosseumArena::Move(FFigure& F, float Dt) const
{
	F.PushTime += Dt;
	F.BalanceTime += Dt;
	if (!bOldFeet && (F.Balance != EBalance::Steady || F.PushVel.Size() > 20.0f))
	{
		// carried by a shove, or falling, down, getting up: he does not walk to his place
		F.Pos += F.PushVel * Dt;
		F.PushVel *= FMath::Exp(-Dt / (F.Balance >= EBalance::Falling ? 0.15f : 0.3f));
		F.Vel *= FMath::Exp(-Dt / 0.1f);
		if (F.Balance >= EBalance::Falling)
		{
			return;
		}
	}
	const FVector2D To = F.Goal - F.Pos;
	FVector2D Want = To / 0.3f;
	if (Want.Size() > F.MaxSpeed)
	{
		Want = Want.GetSafeNormal() * F.MaxSpeed;
	}
	F.Vel += (Want - F.Vel) * (1.0f - FMath::Exp(-Dt * 8.0f));
	F.Pos += F.Vel * Dt;
	if (!bOldFeet && F.bFeetKnown && F.Balance == EBalance::Steady)
	{
		// held to the body: where he is drawn (the pelvis over his feet) is where he is, so a pair whose feet fall
		// behind their planned places do not leave their bodies behind (a lunge leads the pelvis, not the stance)
		const FVector2D Under = F.Body - Flat(Fwd(F.Yaw)) * F.Shown.Lunge;
		const FVector2D Off = F.Pos - Under;
		const float Leash = 40.0f + 0.1f * float(F.Vel.Size());
		if (Off.Size() > Leash)
		{
			F.Pos = Under + Off.GetSafeNormal() * Leash;
		}
	}
	const float Delta = FMath::FindDeltaAngleDegrees(F.Yaw, F.GoalYaw);
	const float TurnRate = (bOldFeet || F.bGait) ? 300.0f : 240.0f;     // degrees a second: in the stance, as fast as the feet can pivot
	F.Yaw = FRotator::NormalizeAxis(F.Yaw + FMath::Clamp(Delta * (1.0f - FMath::Exp(-Dt * 9.0f)), -TurnRate * Dt, TurnRate * Dt));
}

void AColosseumArena::StepFeetOld(FFigure& F, float Dt) const
{
	const FVector Fw = Fwd(F.Yaw), Rt = RightOf(F.Yaw);
	const FPose& P = F.Shown;
	// the stance: the left foot forward along the line to the other, the right back and out (fighting.md: 55-65 cm)
	const float Long = F.Kind == EKind::Retiarius ? 27.0f : (F.Kind == EKind::Hoplomachus ? 33.0f : 31.0f);
	const float Wide = 10.0f + 4.0f * F.Salute.Value;
	const float Square = FMath::Clamp(FMath::Max(F.Salute.Value * 1.5f, F.Rest.Value * 0.5f), 0.0f, 1.0f);   // feet side by side
	FVector2D Home[2];
	Home[0] = F.Pos + Flat(Fw * (FMath::Lerp(Long, 4.0f, Square) + P.Front) - Rt * Wide) + F.Vel * 0.2f;
	Home[1] = F.Pos + Flat(Fw * (FMath::Lerp(-Long, -4.0f, Square) + P.Rear - 20.0f * P.Kneel) + Rt * Wide) + F.Vel * 0.2f;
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
	const float Speed = float(F.Vel.Size());
	const float StepTime = FMath::Lerp(0.26f, 0.16f, FMath::Clamp(Speed / 200.0f, 0.0f, 1.0f));
	for (FFoot& Foot : F.Feet)
	{
		if (Foot.U < 1.0f)
		{
			Foot.U = FMath::Min(1.0f, Foot.U + Dt / StepTime);
			Foot.Pos = FMath::Lerp(Foot.From, Foot.To, Smooth(Foot.U));
			Foot.Lift = FMath::Sin(UE_PI * Foot.U) * FMath::Lerp(5.0f, 11.0f, FMath::Clamp(Speed / 200.0f, 0.0f, 1.0f));
			bFlying |= Foot.U < 1.0f;
		}
		else
		{
			Foot.Lift = 0.0f;
		}
	}
	// one foot at a time, the one furthest from where it should be, once it is more than 9 cm off
	F.SinceStep += Dt;
	if (!bFlying && F.SinceStep > 0.03f)
	{
		const float E0 = FVector2D::Distance(F.Feet[0].Pos, Home[0]);
		const float E1 = FVector2D::Distance(F.Feet[1].Pos, Home[1]);
		const int32 s = E0 >= E1 ? 0 : 1;
		if (FMath::Max(E0, E1) > 9.0f)
		{
			FFoot& Foot = F.Feet[s];
			Foot.From = Foot.Pos;
			Foot.To = Home[s] + F.Vel * 0.1f;
			Foot.U = 0.0f;
			F.SinceStep = 0.0f;
		}
	}
}


// --------------------------------------------------------------------------
// Footwork (reference/footwork.md): the feet step in the fencer's and boxer's order and never slide; the pelvis
// follows them on a damped path that leads each step
// --------------------------------------------------------------------------

namespace
{
	/** Minimum jerk: the swing foot's progress along its step. */
	float MinJerk(float U) { U = FMath::Clamp(U, 0.0f, 1.0f); return U * U * U * (10.0f + U * (6.0f * U - 15.0f)); }
	/**
	 * A walk's or a run's timing by speed: the step period (one foot's landing to the other's), each foot's swing,
	 * the share of a swing the next foot's swing overlaps (a run's flight, both feet off the ground), and how far
	 * into a run (0 a walk, 1 from 4 m/s). Up to 2.5 m/s the walk as before. A run: 200 steps a minute, and each
	 * foot on the ground only while the body travels 64 cm over it (about 0.13 s at 5 m/s).
	 */
	void GaitTiming(float Speed, float& Period, float& Swing, float& Overlap, float& RunK)
	{
		RunK = FMath::Clamp((Speed - 250.0f) / 150.0f, 0.0f, 1.0f);
		Period = FMath::Lerp(FMath::Clamp(0.5f - Speed / 1200.0f, 0.24f, 0.45f), 0.30f, RunK);
		const float Stance = FMath::Lerp(Period, FMath::Clamp(64.0f / FMath::Max(Speed, 1.0f), 0.11f, 0.22f), RunK);
		Swing = 2.0f * Period - Stance;
		Overlap = 1.0f - Period / Swing;
	}
	/**
	 * A run's toe-off: the ankle about 0.45 of the leg's length (87 cm) behind the pelvis, never past 0.6; there the
	 * raised heel still lets the leg reach, bent a little, without the pelvis dipping.
	 */
	constexpr float RunPushOff = 38.0f;
	constexpr float RunToeOffMax = 0.6f * 87.0f;
	/** The swing foot's height through a step: up quickly off the ground, a long low glide in. */
	float ArcShape(float U) { U = FMath::Clamp(U, 0.0f, 1.0f); return FMath::Sin(UE_PI * FMath::Pow(U, 0.75f)); }
	/** A critically damped spring on one number (as FEase). */
	void Spring(double& X, double& V, double Target, float SmoothTime, float Dt)
	{
		const float Omega = 2.0f / FMath::Max(SmoothTime, 1e-3f);
		const float W = Omega * Dt;
		const float E = 1.0f / (1.0f + W + 0.48f * W * W + 0.235f * W * W * W);
		const double Change = X - Target;
		const double Temp = (V + Omega * Change) * Dt;
		V = (V - Omega * Temp) * E;
		X = Target + (Change + Temp) * E;
	}
	/** A small repeatable hash in [0, 1). */
	float Hash01(float X) { return FMath::Frac(FMath::Sin(X * 12.9898f) * 43758.5453f); }
}

AColosseumArena::FStance AColosseumArena::StanceOf(EKind Kind) const
{
	// reference/footwork.md section 7, "Parameters for the code" (balls of the feet here, so the lengths run a
	// little shorter than its heel-to-heel figures): heavy shield, medium shield, light
	FStance S;
	switch (Kind)
	{
	case EKind::Murmillo:
	case EKind::Secutor:
	case EKind::Provocator:
		S.Long = Kind == EKind::Secutor ? 62.0f : Kind == EKind::Provocator ? 58.0f : 60.0f;
		S.Wide = Kind == EKind::Provocator ? 24.0f : 22.0f;
		S.FrontYaw = 8.0f; S.RearYaw = 45.0f;
		S.MaxStep = 32.0f; S.StepTime = 0.26f; S.Arc = 2.5f; S.Bob = 1.2f; S.Bounce = 1.0f; S.BounceHz = 1.6f;   // the knees "breathe"
		S.FrontLoad = 0.55f; S.RearHeel = 12.0f; S.FrontHeel = 3.0f; S.Settle = 0.17f; S.Prep = 0.13f;
		S.GaitSpeed = Kind == EKind::Secutor ? 150.0f : 160.0f;
		break;
	case EKind::Thraex:
		S.Long = 60.0f; S.Wide = 20.0f; S.FrontYaw = 10.0f; S.RearYaw = 50.0f;
		S.MaxStep = 38.0f; S.StepTime = 0.22f; S.Arc = 3.2f; S.Bob = 1.8f; S.Bounce = 1.8f; S.BounceHz = 2.1f;
		S.FrontLoad = 0.5f; S.RearHeel = 16.0f; S.FrontHeel = 6.0f; S.Settle = 0.14f; S.Prep = 0.11f; S.GaitSpeed = 180.0f;
		break;
	case EKind::Hoplomachus:
		S.Long = 64.0f; S.Wide = 20.0f; S.FrontYaw = 5.0f; S.RearYaw = 55.0f;
		S.MaxStep = 40.0f; S.StepTime = 0.22f; S.Arc = 3.2f; S.Bob = 1.8f; S.Bounce = 1.6f; S.BounceHz = 2.0f;
		S.FrontLoad = 0.5f; S.RearHeel = 15.0f; S.FrontHeel = 5.0f; S.Settle = 0.14f; S.Prep = 0.11f; S.GaitSpeed = 180.0f;
		break;
	case EKind::Retiarius:
		S.Long = 52.0f; S.Wide = 18.0f; S.FrontYaw = 12.0f; S.RearYaw = 55.0f;
		S.MaxStep = 48.0f; S.StepTime = 0.18f; S.Arc = 4.2f; S.Bob = 2.6f; S.Bounce = 2.6f; S.BounceHz = 2.3f;
		S.FrontLoad = 0.45f; S.RearHeel = 18.0f; S.FrontHeel = 10.0f; S.Settle = 0.11f; S.Prep = 0.09f; S.GaitSpeed = 210.0f;
		break;
	}
	return S;
}

void AColosseumArena::StepFeet(FFigure& F, float Dt) const
{
	if (bOldFeet)
	{
		StepFeetOld(F, Dt);
		return;
	}
	const FStance& St = F.Stance;
	const FPose& P = F.Shown;
	const FVector Fw = Fwd(F.Yaw), Rt = RightOf(F.Yaw);
	const FVector2D Fw2 = Flat(Fw), Rt2 = Flat(Rt);
	const float Speed = float(F.Vel.Size());
	const bool bReact = F.Balance == EBalance::Stumble || F.Balance == EBalance::Falling;
	const bool bLocked = F.Balance == EBalance::Down || (F.Balance == EBalance::Rising && F.BalanceTime < 0.6f);
	float GaitPeriod, GaitSwing, GaitOverlap, RunK;
	GaitTiming(Speed, GaitPeriod, GaitSwing, GaitOverlap, RunK);
	// a walk or a run (to their place, a rush, a flight): the feet pass each other; otherwise the fighting stance
	F.bGait = Speed > St.GaitSpeed * (F.bGait ? 0.75f : 1.0f);
	const bool bGait = F.bGait;
	const float Square = FMath::Clamp(FMath::Max(F.Salute.Value * 1.5f, F.Rest.Value * 0.5f), 0.0f, 1.0f);   // feet side by side

	// where the balls of the feet belong: the lead (left) ahead and to the left, the rear behind and out, both a
	// little ahead of the moving body; the toes turned as the stance has them
	FVector2D Home[2];
	float HomeYaw[2];
	{
		const float Long = bGait ? 0.0f : FMath::Lerp(St.Long, 6.0f, Square);
		const float Wide = bGait ? 18.0f : FMath::Lerp(St.Wide, 24.0f, Square);
		// in a run the feet are placed from the pelvis itself, which leads the stance middle by a few centimetres
		const FVector2D Root = (bGait ? FMath::Lerp(F.Pos, F.Body, RunK) : F.Pos) + F.Vel * (bGait ? 0.0f : 0.12f) + F.PushVel * 0.3f;
		Home[0] = Root + Flat(Fw * (0.5f * Long + P.Front) - Rt * (0.5f * Wide));
		Home[1] = Root + Flat(Fw * (-0.5f * Long + P.Rear - 20.0f * P.Kneel) + Rt * (0.5f * Wide));
		HomeYaw[0] = F.Yaw + (bGait ? 0.0f : FMath::Lerp(St.FrontYaw, 0.0f, Square));
		HomeYaw[1] = F.Yaw + (bGait ? 5.0f : FMath::Lerp(St.RearYaw, 8.0f, Square));
	}
	if (!F.bFeetKnown)
	{
		for (int32 s = 0; s < 2; ++s)
		{
			FFoot& Ft = F.Feet[s];
			Ft.Pos = Ft.From = Ft.To = Home[s];
			Ft.Yaw = Ft.FromYaw = Ft.ToYaw = HomeYaw[s];
			Ft.U = 1.0f;
			Ft.Lift = 0.0f;
			Ft.Rest = Ft.Pitch = s == 0 ? St.FrontHeel : St.RearHeel;
			Ft.Load = s == 0 ? St.FrontLoad : 1.0f - St.FrontLoad;
			Ft.Kind = EStep::None;
		}
		F.Body = F.Pos + Flat(Fw) * P.Lunge;
		F.BodyVel = FVector2D::ZeroVector;
		F.BodyZ.Set(0.0f);
		F.Pending = -1;
		F.bFeetKnown = true;
	}

	// the feet in the air: along a minimum-jerk path, a quick lift and a low glide in, the heel and toe rolling
	for (int32 s = 0; s < 2; ++s)
	{
		FFoot& Ft = F.Feet[s];
		Ft.Rest = (s == 0 ? St.FrontHeel : St.RearHeel) * (1.0f - P.Kneel);
		if (!bGait)
		{
			// on the balls of the feet: the heel of the foot the weight leaves comes up, and both rise with the bounce
			Ft.Rest += F.Live * (8.0f * FMath::Max(0.0f, s == 0 ? -F.Shift.Value : F.Shift.Value) + 2.5f * St.Bounce * F.Hop) * (1.0f - P.Kneel);
		}
		if (s == 1 && P.Front > 20.0f)
		{
			Ft.Rest *= 0.3f;        // in a lunge the rear foot is flat, driving
		}
		if (!Ft.Swinging())
		{
			Ft.Down += Dt;
			// down: the landing rolls flat to the heel's resting lift (heel first: the toe lowers; ball first: the heel);
			// in a run the heel comes up as the body passes over the foot, so it pushes off from the ball
			float Rest = Ft.Rest;
			if (F.bGait && RunK > 0.0f)
			{
				const float Behind = -float(FVector2D::DotProduct(Ft.Pos - F.Body, F.Vel.GetSafeNormal()));
				Rest = FMath::Lerp(Ft.Rest, 45.0f, RunK * FMath::Clamp((Behind + 10.0f) / 50.0f, 0.0f, 1.0f));
			}
			Ft.Pitch += (Rest - Ft.Pitch) * (1.0f - FMath::Exp(-Dt / 0.045f));
			continue;
		}
		const float Before = Ft.U;
		Ft.U = FMath::Min(1.0f, Ft.U + Dt / Ft.Dur);
		const bool bHeelFirst = Ft.Kind == EStep::Gait || (s == 0 && (Ft.Kind == EStep::Advance || Ft.Kind == EStep::Lunge));
		const float Push = Ft.Kind == EStep::Pivot ? 12.0f : Ft.Kind == EStep::Adjust ? 6.0f : Ft.Kind == EStep::Lateral ? 10.0f
			: Ft.Kind == EStep::Gait ? 18.0f + 27.0f * RunK : 18.0f;
		const float LandPitch = bHeelFirst ? (Ft.Kind == EStep::Lunge ? -14.0f : -9.0f) : (Ft.Kind == EStep::Adjust ? 3.0f : 9.0f);
		if (Ft.U <= 0.0f)
		{
			// the weight going off it: the heel rising, the ball still down
			const float Prep = FMath::Clamp(1.0f + Ft.U * Ft.Dur / FMath::Max(St.Prep, 0.01f), 0.0f, 1.0f);
			Ft.Pitch = FMath::Lerp(Ft.Rest, Push, Smooth(Prep) * 0.6f);
			continue;
		}
		if (Before <= 0.0f)
		{
			Ft.From = Ft.Pos;
		}
		const float U = Ft.U;
		const bool bRunSwing = Ft.Kind == EStep::Gait && RunK > 0.0f;
		if (bRunSwing && U < 0.6f)
		{
			// a run's foot is aimed again through the first half of its swing, as the body speeds up or slows, so it
			// still lands just ahead of the pelvis (a step planned at a slower speed would otherwise land behind it)
			const FVector2D Want = Home[s] + F.Vel * ((1.0f - U) * Ft.Dur + 35.0f / FMath::Max(Speed, 1.0f));
			Ft.To += (Want - Ft.To) * (1.0f - FMath::Exp(-Dt / 0.05f));
		}
		float H = MinJerk(U);
		if (bRunSwing)
		{
			// a run: the foot keeps pace with the body from the push-off and comes through relative to the pelvis
			// (minimum jerk on that part only), so it neither trails a straight leg behind nor reaches out in front
			const float Travel = Speed * Ft.Dur;
			const float Len = float(FVector2D::Distance(Ft.From, Ft.To));
			const float Rel = FMath::Max(Len - Travel, 1.0f);
			H = FMath::Lerp(H, (FMath::Min(Travel, Len) * U + Rel * H) / FMath::Max(FMath::Min(Travel, Len) + Rel, 1.0f), RunK);
		}
		Ft.Pos = FMath::Lerp(Ft.From, Ft.To, H);
		Ft.Yaw = Ft.FromYaw + FMath::FindDeltaAngleDegrees(Ft.FromYaw, Ft.ToYaw) * H;
		if (Ft.Kind == EStep::Pivot)
		{
			Ft.Lift = 0.0f;
			Ft.Pitch = FMath::Lerp(Ft.Rest, Push, FMath::Sin(UE_PI * U));     // turning on the ball, the heel up
		}
		else
		{
			// a run's heel kick: up early, towards the seat, so the trailing leg folds at the knee
			Ft.Lift = bRunSwing ? Ft.Arc * FMath::Sin(UE_PI * FMath::Pow(FMath::Clamp(U, 0.0f, 1.0f), 0.75f - 0.2f * RunK)) : Ft.Arc * ArcShape(U);
			const float Off = FMath::Lerp(0.6f * Push, 0.0f, Smooth(U / 0.35f));
			Ft.Pitch = U < 0.35f ? Off : FMath::Lerp(0.0f, LandPitch, Smooth((U - 0.35f) / 0.5f));
		}
		if (Ft.U >= 1.0f)
		{
			Ft.Pos = Ft.To;
			Ft.Yaw = Ft.ToYaw;
			Ft.Lift = 0.0f;
			Ft.Down = 0.0f;
		}
	}

	// the stance's rules: the lead foot ahead of the rear and to its left, never crossing or closing
	auto Violates = [&]() {
		if (bGait || Square > 0.5f)
		{
			return false;
		}
		const FVector2D Rel = F.Feet[0].Pos - F.Feet[1].Pos;
		const float A = float(FVector2D::DotProduct(Rel, Fw2)), L = float(FVector2D::DotProduct(Rel, Rt2));
		return A < 16.0f || L > -9.0f || Rel.Size() > St.Long + 85.0f;
	};

	// the next step: only one foot leaves the ground at a time (a run excepted); after the first foot of a
	// step-drag the other follows to restore the stance
	const bool bAir = F.Feet[0].Swinging() || F.Feet[1].Swinging();
	if (!bLocked && bGait && !bReact && RunK > 0.0f)
	{
		// a run: the planted foot pushes off as its ankle passes the toe-off distance behind the pelvis, or on the beat
		// (the other foot through its share of the swing); the feet keep the beat between them, a step each half
		// cycle, unless the foot would go past 0.6 of a leg behind
		const FVector2D Dir = F.Vel.GetSafeNormal();
		int32 Go = INDEX_NONE;
		float Worst = RunPushOff - Speed * Dt;     // the pelvis moves on this frame (MoveBody comes after)
		for (int32 s = 0; s < 2; ++s)
		{
			const FFoot& Ft = F.Feet[s];
			if (Ft.Swinging())
			{
				continue;
			}
			const float PR = FMath::DegreesToRadians(FMath::Max(Ft.Pitch, 0.0f));
			const FVector2D AnkleAt = Ft.Pos + Flat(Fwd(Ft.Yaw)) * (-12.0f * FMath::Cos(PR) + 8.0f * FMath::Sin(PR));
			const float Behind = -float(FVector2D::DotProduct(AnkleAt - F.Body, Dir));
			const FFoot& Other = F.Feet[1 - s];
			const bool bBeat = !Other.Swinging() || Other.U >= 0.75f - GaitOverlap;
			const bool bHard = Behind > RunToeOffMax - Speed * Dt;
			const bool bClock = Other.Swinging() && Other.Kind == EStep::Gait && Other.U >= 1.0f - GaitOverlap && Behind > 10.0f && Ft.Down >= 0.05f;
			if (bHard || (Behind > Worst && bBeat && Ft.Down >= 0.05f) || bClock)
			{
				Worst = FMath::Max(Worst, Behind);
				Go = s;
			}
		}
		if (Go != INDEX_NONE)
		{
			PlanStep(F, Go, Home, HomeYaw, false);
			F.Pending = -1;
			F.Quiet = 0.0f;
			return;
		}
	}
	if (bAir || bLocked)
	{
		F.Quiet = 0.0f;
		return;
	}
	F.Quiet += Dt;
	float E[2];
	for (int32 s = 0; s < 2; ++s)
	{
		E[s] = float(FVector2D::Distance(Home[s], F.Feet[s].Pos)) + 0.3f * FMath::Abs(FMath::FindDeltaAngleDegrees(F.Feet[s].Yaw, HomeYaw[s]));
	}
	// how far the line the feet stand on is off the line he is turning to (the lead from the rear)
	const bool bCanTurn = !bGait && !bReact && Square < 0.5f && P.Kneel < 0.2f;
	const FVector2D FwG = Flat(Fwd(F.GoalYaw)), RtG = Flat(RightOf(F.GoalYaw));
	const FVector2D TurnWant = FwG * (St.Long + P.Front - P.Rear) - RtG * St.Wide;
	float TurnErr = 0.0f;
	{
		// judged against where he faces now and where he is turning to, whichever is further off (after a walk the
		// feet can be left crossed with no turn at all)
		const FVector2D Has = F.Feet[0].Pos - F.Feet[1].Pos;
		const FVector2D Now = Fw2 * (St.Long + P.Front - P.Rear) - Rt2 * St.Wide;
		const float HasDeg = FMath::RadiansToDegrees(FMath::Atan2(Has.Y, Has.X));
		TurnErr = FMath::Max(FMath::Abs(FMath::FindDeltaAngleDegrees(HasDeg, FMath::RadiansToDegrees(FMath::Atan2(TurnWant.Y, TurnWant.X)))),
			FMath::Abs(FMath::FindDeltaAngleDegrees(HasDeg, FMath::RadiansToDegrees(FMath::Atan2(Now.Y, Now.X)))));
	}
	// a turn's rear step lands within the leg's reach of the pelvis too (as PlanStep's steps): a pose that has the
	// rear foot back (a stop thrust) would otherwise put it a metre behind the lead
	auto InReach = [&F](const FVector2D& T)
	{
		const FVector2D BodyAt = F.Body + F.BodyVel * 0.2f;
		const FVector2D Off = T - BodyAt;
		return Off.Size() > 66.0f ? BodyAt + Off.GetSafeNormal() * 66.0f : T;
	};
	if (F.Pending >= 0 && !F.bTurnStep && bCanTurn && TurnErr > 35.0f)
	{
		F.Pending = -1;          // a turn comes first: the drag step is dropped and the turn's pivot made instead
	}
	if (F.Pending >= 0)
	{
		const int32 s = F.Pending;
		F.Pending = -1;
		if (F.bTurnStep)
		{
			F.TurnRear = F.Feet[0].Pos - TurnWant;      // where the goal is now (it may have gone on turning)
			// the turn's second half: the rear foot round behind the pivoted lead, to its place on the new line
			F.bTurnStep = false;
			FFoot& Ft = F.Feet[1];
			Ft.From = Ft.Pos;
			Ft.To = InReach(F.TurnRear);
			Ft.FromYaw = Ft.Yaw;
			Ft.ToYaw = F.GoalYaw + St.RearYaw;
			const float Len = float(FVector2D::Distance(Ft.From, Ft.To));
			Ft.Kind = Len < 6.0f ? EStep::Adjust : EStep::Lateral;
			Ft.Dur = St.StepTime * FMath::Clamp(0.7f + 0.3f * Len / 30.0f, 0.7f, 1.3f);
			Ft.Arc = St.Arc * FMath::Clamp(Len / 25.0f, 0.5f, 1.3f);
			Ft.U = 0.0f;
			F.Quiet = 0.0f;
			return;
		}
		if (E[s] > 2.0f || Violates())
		{
			PlanStep(F, s, Home, HomeYaw, true);
		}
		return;
	}
	// a fast turn (footwork.md 2.3, the pivot): when the line the feet stand on is more than 35 degrees off where
	// he is turning to, the lead turns on its ball where it stands, at once, and the rear then steps round behind
	// it, so the stance holds through the turn instead of being dragged after it
	if (bCanTurn)
	{
		const FVector2D Want = TurnWant;
		const float Err = TurnErr;
		if (Err > 30.0f)
		{
			FFoot& Ld = F.Feet[0];
			Ld.From = Ld.To = Ld.Pos;
			Ld.FromYaw = Ld.Yaw;
			Ld.ToYaw = F.GoalYaw + St.FrontYaw;
			Ld.Kind = EStep::Pivot;
			Ld.Dur = FMath::Clamp(0.10f + Err / 900.0f, 0.12f, 0.22f);
			Ld.Arc = 0.0f;
			Ld.U = 0.0f;
			// the ball stays on the ground as it turns, so the rear can step round in the same moment, starting a
			// little after (a quick turn is one movement, not two)
			FFoot& Rr = F.Feet[1];
			Rr.From = Rr.Pos;
			Rr.To = InReach(Ld.Pos - Want);
			Rr.FromYaw = Rr.Yaw;
			Rr.ToYaw = F.GoalYaw + St.RearYaw;
			const float Len = float(FVector2D::Distance(Rr.From, Rr.To));
			Rr.Kind = Len < 6.0f ? EStep::Adjust : EStep::Lateral;
			Rr.Dur = St.StepTime * FMath::Clamp(0.7f + 0.3f * Len / 30.0f, 0.7f, 1.3f);
			Rr.Arc = St.Arc * FMath::Clamp(Len / 25.0f, 0.5f, 1.3f);
			Rr.U = -0.35f * Ld.Dur / FMath::Max(Rr.Dur, 0.05f);
			F.bTurnStep = false;
			F.Pending = -1;
			F.Quiet = 0.0f;
			return;
		}
	}
	const float Trigger = bReact ? 4.0f : bGait ? 5.0f : FMath::Lerp(9.0f, 6.0f, FMath::Clamp((St.MaxStep - 32.0f) / 16.0f, 0.0f, 1.0f));
	const bool bAdjust = F.Quiet > F.NextAdjust && FMath::Max(E[0], E[1]) > 2.5f;     // a small settling step
	if (FMath::Max(E[0], E[1]) > Trigger || Violates() || bAdjust)
	{
		int32 First;
		const FVector2D Travel = 0.5 * (Home[0] + Home[1]) - 0.5 * (F.Feet[0].Pos + F.Feet[1].Pos);
		if (bGait || FMath::Min(E[0], E[1]) < 3.0f || Travel.Size() < 3.0f)
		{
			First = E[0] >= E[1] ? 0 : 1;            // one foot wants to move (a lunge, its recovery, a pivot)
		}
		else
		{
			// the foot on the side the stance goes to moves first: forward the lead, back the rear, sideways the
			// foot on that side
			First = FVector2D::DotProduct(F.Feet[0].Pos - F.Feet[1].Pos, Travel) >= 0.0 ? 0 : 1;
		}
		PlanStep(F, First, Home, HomeYaw, false);
		F.Pending = bGait ? -1 : 1 - First;
		F.Quiet = 0.0f;
		// never long planted (the user's note: not glued to the ground): a small resetting step every half second or so
		F.NextAdjust = (IsHeavy(F.Kind) ? 0.9f : F.Kind == EKind::Retiarius ? 0.45f : 0.6f) * FMath::Lerp(1.0f, 1.35f, Hash01(Clock * 3.1f + F.Seed * 17.0f));
	}
}

void AColosseumArena::PlanStep(FFigure& F, int32 s, const FVector2D Home[2], const float HomeYaw[2], bool bDrag) const
{
	const FStance& St = F.Stance;
	const FPose& P = F.Shown;
	FFoot& Ft = F.Feet[s];
	const FFoot& O = F.Feet[1 - s];
	const FVector2D Fw2 = Flat(Fwd(F.Yaw)), Rt2 = Flat(RightOf(F.Yaw));
	const bool bGait = F.bGait;
	const float Speed = float(F.Vel.Size());

	// where to: home, ahead of the moving body by the step's time; in a run beyond it, so the next step passes
	const bool bReact = F.Balance == EBalance::Stumble || F.Balance == EBalance::Falling;
	const float Lunge = s == 0 ? FMath::Max(0.0f, P.Front) : 0.0f;
	float GaitPeriod, GaitSwing, GaitOverlap, RunK;
	GaitTiming(Speed, GaitPeriod, GaitSwing, GaitOverlap, RunK);
	// in a run the ball lands about 35 cm ahead of the pelvis (the ankle 25), under the body rather than reaching out
	const float LeadTime = bGait ? FMath::Lerp(0.35f, GaitSwing + 35.0f / FMath::Max(Speed, 1.0f), RunK) : (bDrag ? 0.15f : 0.3f);
	FVector2D T = Home[s] + F.Vel * LeadTime + F.PushVel * (bReact ? 0.15f : 0.0f);
	// a recovery step reaches further (footwork.md 6.6: 35-80 cm); a walk's or a run's stride as long as its speed needs
	const float MaxLen = bGait ? FMath::Max(1.8f * St.MaxStep, (2.4f + 1.2f * RunK) * GaitPeriod * Speed) : (bReact ? 1.6f : 1.0f) * St.MaxStep + 1.2f * Lunge;
	FVector2D D = T - Ft.Pos;
	if (D.Size() > MaxLen)
	{
		T = Ft.Pos + D.GetSafeNormal() * MaxLen;
	}
	// the planted foot's rules (in the stance's frame, the lead relative to the rear)
	{
		const float Sg = s == 0 ? 1.0f : -1.0f;
		const FVector2D Rel = (T - O.Pos) * Sg;
		float A = float(FVector2D::DotProduct(Rel, Fw2)), L = float(FVector2D::DotProduct(Rel, Rt2));
		if (bGait)
		{
			L = FMath::Min(L, -8.0f);               // passing, but never on to the other's line
		}
		else
		{
			A = FMath::Clamp(A, 18.0f, St.Long + 75.0f);
			L = FMath::Clamp(L, -St.Wide - 18.0f, -13.0f);
		}
		T = O.Pos + (Fw2 * A + Rt2 * L) * Sg;
	}
	if (!bGait && !bReact)
	{
		// never beyond the leg's reach of the pelvis as it will be when the foot lands (a rear step back under a
		// thrust while the body goes the other way): the ball within 66 cm of it, or the pelvis would drop to reach it
		const FVector2D BodyAt = F.Body + F.BodyVel * 0.2f;
		const FVector2D Off = T - BodyAt;
		if (Off.Size() > 66.0f)
		{
			T = BodyAt + Off.GetSafeNormal() * 66.0f;
		}
	}
	static const bool bPlanLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumRunLog"));
	if (bPlanLog && bGait && RunK > 0.0f)
	{
		const FVector2D VD = F.Vel.GetSafeNormal();
		UE_LOG(LogTemp, Display, TEXT("PlanLog t=%.3f fig %d foot %d T %.0f home %.0f from %.0f pos %.0f lead %.3f dur %.3f maxlen %.0f"), Clock, int32(&F - Figures.GetData()), s,
			FVector2D::DotProduct(T - F.Body, VD), FVector2D::DotProduct(Home[s] - F.Body, VD), FVector2D::DotProduct(Ft.Pos - F.Body, VD),
			FVector2D::DotProduct(F.Pos - F.Body, VD), LeadTime, GaitSwing, MaxLen);
	}
	Ft.From = Ft.Pos;
	Ft.To = T;
	Ft.FromYaw = Ft.Yaw;
	Ft.ToYaw = HomeYaw[s];
	const float Len = float(FVector2D::Distance(Ft.From, Ft.To));
	const float Along = float(FVector2D::DotProduct(Ft.To - Ft.From, Fw2));
	const float Turn = FMath::Abs(FMath::FindDeltaAngleDegrees(Ft.FromYaw, Ft.ToYaw));
	if (bGait) Ft.Kind = EStep::Gait;
	else if (Len < 2.5f && Turn > 3.0f) { Ft.Kind = EStep::Pivot; Ft.To = Ft.From; }     // turns on the ball where it is
	else if (Len < 2.5f) Ft.Kind = EStep::Adjust;
	else if (s == 0 && Lunge > 12.0f && Along > 0.0f) Ft.Kind = EStep::Lunge;
	else if (s == 0 && !bDrag && Along < -4.0f && FMath::Abs(Along) > 0.5f * Len) Ft.Kind = EStep::Recover;
	else if (Len < 6.0f) Ft.Kind = EStep::Adjust;
	else if (FMath::Abs(Along) < 0.5f * Len) Ft.Kind = EStep::Lateral;
	else Ft.Kind = Along > 0.0f ? EStep::Advance : EStep::Retreat;

	// how long: a 30 cm step in StepTime, shorter steps quicker; the drag foot a little quicker still; a run by its speed
	float Dur = St.StepTime * FMath::Clamp(0.6f + 0.4f * Len / 30.0f, 0.6f, 1.5f) * (bDrag ? 0.85f : 1.0f);
	if (Ft.Kind == EStep::Lunge) Dur = FMath::Max(0.22f, 0.8f * St.StepTime + Lunge / 400.0f);
	if (Ft.Kind == EStep::Gait) Dur = GaitSwing;
	if (Ft.Kind == EStep::Pivot) Dur = FMath::Clamp(0.15f + Turn / 300.0f, 0.15f, 0.35f);
	if (bReact)
	{
		Dur = FMath::Clamp(Dur * 0.7f, 0.16f, 0.24f);     // recovery steps: a 170 ms swing (footwork.md 6.3)
	}
	Ft.Dur = Dur;
	const float ArcK = Ft.Kind == EStep::Adjust ? 0.8f : Ft.Kind == EStep::Lunge ? 1.5f : Ft.Kind == EStep::Gait ? 1.8f : Ft.Kind == EStep::Pivot ? 0.0f : 1.0f;
	Ft.Arc = St.Arc * ArcK * FMath::Clamp(Len / 25.0f, 0.5f, 1.3f);
	if (Ft.Kind == EStep::Gait)
	{
		Ft.Arc = FMath::Lerp(Ft.Arc, 30.0f, RunK);       // a run: the heel kicks up about 30 cm
	}
	// the weight shifts off the foot before it lifts (less for the following foot, none in a run)
	const float Prep = (bGait || bReact) ? 0.0f : St.Prep * (bDrag ? 0.4f : 1.0f) * (Ft.Kind == EStep::Lunge ? 0.5f : 1.0f);
	Ft.U = -Prep / FMath::Max(Dur, 0.05f);
}

void AColosseumArena::MoveBody(FFigure& F, float Dt) const
{
	const FStance& St = F.Stance;
	const FPose& P = F.Shown;
	const FVector Fw = Fwd(F.Yaw);
	if (bOldFeet)
	{
		F.Body = F.Pos + Flat(Fw) * P.Lunge;
		F.BodyZ.Set(-0.25f * (F.Feet[0].Lift + F.Feet[1].Lift));
		F.HipTurn.Set(0.0f);
		return;
	}
	// the support: between the ankles, by each foot's share of the weight (a foot about to lift has given it up)
	float W[2];
	FVector2D Ankle[2];
	for (int32 s = 0; s < 2; ++s)
	{
		FFoot& Ft = F.Feet[s];
		// the weight rocking from foot to foot (Animate's Shift), 20% either way
		const float Front = F.bGait ? St.FrontLoad : FMath::Clamp(St.FrontLoad + 0.2f * F.Shift.Value, 0.2f, 0.8f);
		const float Base = s == 0 ? Front : 1.0f - Front;
		float Want = Base;
		if (Ft.Swinging())
		{
			Want = Ft.U <= 0.0f ? Base * FMath::Clamp(-Ft.U * Ft.Dur / FMath::Max(St.Prep, 0.01f), 0.0f, 1.0f) : 0.0f;
		}
		Ft.Load += (Want - Ft.Load) * (1.0f - FMath::Exp(-Dt / 0.05f));
		W[s] = FMath::Max(Ft.Load, 0.02f);
		Ankle[s] = Ft.Pos - Flat(Fwd(Ft.Yaw)) * 11.0f;
	}
	const FVector2D Even = 0.5 * (Ankle[0] + Ankle[1]);
	const FVector2D Loaded = (Ankle[0] * W[0] + Ankle[1] * W[1]) / (W[0] + W[1]);
	const FVector2D Support = FMath::Lerp(Even, Loaded, 0.35f);
	// the pose's pelvis (a lunge, a press), drawn ahead by the body's motion: it leads the step, within reach
	// (and carried a little sideways with the weight, Animate's Sway)
	const FVector2D Intent = F.Pos + Flat(Fw) * P.Lunge + Flat(RightOf(F.Yaw)) * F.Sway.Value;
	F.IntentVel = Dt > 0.0f && !F.IntentPrev.IsZero() ? FMath::Lerp(F.IntentVel, (Intent - F.IntentPrev) / Dt, 0.5f) : FVector2D::ZeroVector;
	F.IntentPrev = Intent;
	FVector2D Lead = Intent + F.Vel * 0.08f - Support;
	const float RunLead = F.bGait ? 0.15f * FMath::Clamp((float(F.Vel.Size()) - 250.0f) / 150.0f, 0.0f, 1.0f) * float(F.Vel.Size()) : 0.0f;
	const float MaxLead = F.Balance >= EBalance::Falling ? 90.0f : F.bGait ? 30.0f + RunLead : 24.0f;   // a run: over the stride
	if (Lead.Size() > MaxLead)
	{
		Lead = Lead.GetSafeNormal() * MaxLead;
	}
	const FVector2D Target = Support + Lead;
	Spring(F.Body.X, F.BodyVel.X, Target.X, F.bGait ? 0.09f : St.Settle, Dt);
	Spring(F.Body.Y, F.BodyVel.Y, Target.Y, F.bGait ? 0.09f : St.Settle, Dt);

	// up and down: a little rise through each step, the light types' bounce on the balls of the feet, and never
	// higher than the planted legs reach
	float Bob = 0.0f;
	for (const FFoot& Ft : F.Feet)
	{
		if (Ft.Swinging() && Ft.U > 0.0f && Ft.Kind != EStep::Pivot)
		{
			Bob += (Ft.Kind == EStep::Gait ? 2.0f : 1.0f) * St.Bob * FMath::Sin(UE_PI * Ft.U);
		}
	}
	const bool bQuietFeet = !F.Feet[0].Swinging() && !F.Feet[1].Swinging();
	const float BouncePh = UE_TWO_PI * St.BounceHz * (Clock + F.Seed * 3.0f);
	// the knees working: down and up about the pose's height (Animate's Hop is the same phase, for the heels)
	const float Bounce = St.Bounce * -0.5f * FMath::Cos(BouncePh) * (bQuietFeet ? 1.0f : 0.5f) * (F.Action ? 0.6f : 1.0f) * F.Live;
	const FVector Rt = RightOf(F.Yaw);
	// a run is upright: the pelvis 6 cm above the fighting crouch, the stance knee bent about 45 degrees
	const float RunRise = F.bGait ? 6.0f * FMath::Clamp((float(F.Vel.Size()) - 250.0f) / 150.0f, 0.0f, 1.0f) : 0.0f;
	float Drop = 0.0f;
	for (int32 s = 0; s < 2; ++s)
	{
		const FFoot& Ft = F.Feet[s];
		if (Ft.Swinging() && Ft.U > 0.0f)
		{
			continue;
		}
		const FVector2D Hip = F.Body + Flat(Rt) * (s == 0 ? -10.0f : 10.0f);
		FVector2D AnkleAt = Ankle[s];
		float AnkleZ = 8.0f;
		if (F.bGait || Ft.Pitch > 1.0f)
		{
			// as Joints places it: turned about the ball, so a heel raised (for the push, or on the balls of the feet)
			// lifts the ankle
			const float PR = FMath::DegreesToRadians(FMath::Max(Ft.Pitch, 0.0f));
			AnkleAt = Ft.Pos + Flat(Fwd(Ft.Yaw)) * (-12.0f * FMath::Cos(PR) + 8.0f * FMath::Sin(PR));
			AnkleZ = 12.0f * FMath::Sin(PR) + 8.0f * FMath::Cos(PR);
		}
		const float H = float(FVector2D::Distance(Hip, AnkleAt));
		const float Reach = 0.975f * 87.0f;
		const float MaxZ = AnkleZ + FMath::Sqrt(FMath::Max(Reach * Reach - H * H, 100.0f));
		float Need = P.PelvisZ + Bob + Bounce + RunRise - MaxZ;
		if (RunRise > 0.0f && FVector2D::DotProduct(AnkleAt - F.Body, F.Vel.GetSafeNormal()) < -20.0f)
		{
			// a run's pushing foot (behind the pelvis, on its toes, about to leave) does not pull the pelvis down: the
			// leg straightens and the foot goes, rather than the body sinking into the push
			Need = FMath::Min(Need, (1.0f - RunRise / 6.0f) * Need);
		}
		Drop = FMath::Max(Drop, Need);
	}
	F.BodyZ.Target = Bob + Bounce + RunRise - Drop;
	F.BodyZ.Step(Dt, 0.06f);
	// the hips turn with the shoulders, half as far, and ahead of them (Animate samples their turn early)
	F.HipTurn.Step(Dt, 0.06f);
	UpdateBalance(F, Dt);
}

void AColosseumArena::Shove(FFigure& F, const FVector2D& Dir, float Speed, bool bDown) const
{
	// the same blow moves a light man further (footwork.md 6.6: heavy 88 kg, medium 85, light 78 with kit)
	const float Mass = IsHeavy(F.Kind) ? 88.0f : F.Kind == EKind::Retiarius ? 78.0f : 85.0f;
	const float V = Speed * 85.0f / Mass;
	F.PushVel += Dir * (0.8f * V);
	F.BodyVel += Dir * (1.1f * V);          // the trunk and pelvis go first, the feet answer after
	F.PushTime = 0.0f;
	F.bKnockdown = F.bKnockdown || bDown;
}

void AColosseumArena::UpdateBalance(FFigure& F, float Dt) const
{
	if (bOldFeet)
	{
		return;
	}
	// the extrapolated centre of mass (Hof 2005): the pelvis over the ground plus its velocity, less what the man
	// means to do, over omega0 = sqrt(g / l), 3.3 per second for a crouched fighter
	// (the pose's own motion is his; the part of it a shove carries is not)
	const FVector2D XCom = F.Body + (F.BodyVel - (F.IntentVel - F.PushVel)) / 3.3f;
	// the base of support: heel and toe of each foot on the ground, 4 cm either side
	TArray<FVector2D, TInlineAllocator<8>> Pts;
	for (const FFoot& Ft : F.Feet)
	{
		// a foot in the air counts where it is going to land (a step he chose, or a recovery step, catches him);
		// but just after a shove he is judged on the feet he has on the ground
		const bool bAir = Ft.Swinging() && Ft.U > 0.0f;
		if (bAir && F.PushTime < 0.35f)
		{
			continue;
		}
		const FVector2D At = bAir ? Ft.To : Ft.Pos;
		const FVector2D D = Flat(Fwd(bAir ? Ft.ToYaw : Ft.Yaw)), L(-D.Y, D.X);
		for (const FVector2D& Q : {At + D * 6.0f + L * 4.0f, At + D * 6.0f - L * 4.0f, At - D * 18.0f + L * 4.0f, At - D * 18.0f - L * 4.0f})
		{
			Pts.Add(Q);
		}
	}
	// how far outside it the XCoM is (negative inside): the convex hull's edges by gift wrapping
	float Outside = 100.0f;
	if (Pts.Num() >= 3)
	{
		TArray<FVector2D, TInlineAllocator<8>> Hull;
		int32 Start = 0;
		for (int32 i = 1; i < Pts.Num(); ++i) if (Pts[i].X < Pts[Start].X) Start = i;
		int32 Cur = Start;
		do
		{
			Hull.Add(Pts[Cur]);
			int32 Next = (Cur + 1) % Pts.Num();
			for (int32 i = 0; i < Pts.Num(); ++i)
			{
				if (FVector2D::CrossProduct(Pts[Next] - Pts[Cur], Pts[i] - Pts[Cur]) < 0.0f) Next = i;
			}
			Cur = Next;
		} while (Cur != Start && Hull.Num() < 9);
		bool bIn = true;
		float Near = 1e9f;
		for (int32 i = 0; i < Hull.Num(); ++i)
		{
			const FVector2D A = Hull[i], B = Hull[(i + 1) % Hull.Num()];
			const FVector2D E = B - A;
			if (FVector2D::CrossProduct(E, XCom - A) < 0.0f) bIn = false;
			const float T = FMath::Clamp(float(FVector2D::DotProduct(XCom - A, E) / FMath::Max(E.SizeSquared(), 1e-3)), 0.0f, 1.0f);
			Near = FMath::Min(Near, float(FVector2D::Distance(XCom, A + E * T)));
		}
		Outside = bIn ? -Near : Near;
	}
	F.Unsteady = Outside > 0.0f ? F.Unsteady + Dt : FMath::Max(0.0f, F.Unsteady - 2.0f * Dt);
	const bool bShoved = F.PushTime < 0.35f;     // only a blow or a shove unbalances him, at once; his own moves are his
	const float Recover = (IsHeavy(F.Kind) ? 1.0f : F.Kind == EKind::Retiarius ? 1.5f : 1.25f) * 40.0f;   // the furthest a recovery step can catch
	switch (F.Balance)
	{
	case EBalance::Steady:
		if (bShoved && (Outside > 3.0f || F.bKnockdown))
		{
			UE_LOG(LogTemp, Display, TEXT("Colosseum: %s off balance, %.0f cm outside"), F.Kind == EKind::Thraex ? TEXT("thraex") : TEXT("other"), Outside);
			F.Balance = EBalance::Stumble;
			F.BalanceTime = 0.0f;
			F.Action = &Reacts.FindChecked(F.Kind)[0];      // the guard broken, arms out
			F.ActionClock = 0.0f;
		}
		break;
	case EBalance::Stumble:
		if ((F.bKnockdown && F.BalanceTime > 0.12f) || Outside > Recover || F.Unsteady > 0.8f)
		{
			F.Balance = EBalance::Falling;               // the recovery failed
			F.BalanceTime = 0.0f;
			F.Action = &Reacts.FindChecked(F.Kind)[1];
			F.ActionClock = 0.0f;
			F.bFallCounted = false;
		}
		else if (Outside < 0.0f && F.PushVel.Size() < 25.0f && F.BalanceTime > 0.5f)
		{
			F.Balance = EBalance::Steady;                // caught himself
			F.bKnockdown = false;
		}
		break;
	case EBalance::Falling:
		if (F.BalanceTime > 0.95f)
		{
			F.Balance = EBalance::Down;
			F.BalanceTime = 0.0f;
			F.bKnockdown = false;
		}
		break;
	case EBalance::Rising:
		if (!F.Action)
		{
			F.Balance = EBalance::Steady;
			F.BalanceTime = 0.0f;
		}
		break;
	default:
		break;
	}
}

// --------------------------------------------------------------------------
// The capsules
// --------------------------------------------------------------------------

void AColosseumArena::Joints(const FFigure& F, FSkel& S) const
{
	// the joint computation of Build, kept apart so a skinned body (AGhostGladiator) follows the same joints
	const FPose& P = F.Shown;
	const EKind K = F.Kind;
	const bool bRet = K == EKind::Retiarius;
	const FVector Fw = Fwd(F.Yaw), Rt = RightOf(F.Yaw);
	S.Kind = K;
	S.Pos = FVector(F.Pos, 0.0);
	S.Fw = Fw;
	S.Rt = Rt;

	// trunk: the pelvis over the feet, the spine leaning into the fight, the shoulders turned left-forward
	// footwork (reference/footwork.md): the pelvis on its own damped path over the feet (MoveBody); the hands carried with it
	const FVector Pelvis = FVector(F.Body, 0.0) + Up * (P.PelvisZ + F.BodyZ.Value);
	const FVector BodyRoot = FVector(F.Body, 0.0) - Fw * P.Lunge;
	auto AtBody = [&](const FVector& L) { return BodyRoot + Fw * L.X - Rt * L.Y + Up * L.Z; };
	const float HipRad = FMath::DegreesToRadians(-F.HipTurn.Value);
	S.PelvisRt = Rt * FMath::Cos(HipRad) + Fw * FMath::Sin(HipRad);
	// the elbows' and knees' bend sides: continuous and damped, moved once a tick (Joints runs several times)
	const bool bAdvance = F.SideClock != Clock;
	const float SideDt = bAdvance && F.SideClock >= 0.0f ? Clock - F.SideClock : 0.0f;
	F.SideClock = Clock;
	auto PerpTo = [](const FVector& V, const FVector& Axis) { return (V - Axis * FVector::DotProduct(V, Axis)).GetSafeNormal(); };
	auto Bend = [&](const FVector& Root, FVector& Target, float L1, float L2, const FVector& Pole, FVector& Kept, FVector& OutSide) -> FVector
	{
		const FVector D = Target - Root;
		const float Dist = FMath::Clamp(float(D.Size()), 1.0f, L1 + L2 - 0.5f);
		const FVector Axis = D.GetSafeNormal();
		Target = Root + Axis * Dist;
		const float Along = (L1 * L1 - L2 * L2 + Dist * Dist) / (2.0f * Dist);
		const float Out = FMath::Sqrt(FMath::Max(L1 * L1 - Along * Along, 0.0f));
		const FVector PoleN = Pole.GetSafeNormal();
		FVector Want = PerpTo(PoleN, Axis);
		const FVector Was = PerpTo(Kept, Axis);
		if (bOldFeet || Was.IsNearlyZero())
		{
			Kept = Want;
		}
		else
		{
			// where the pole lies along the limb its side means nothing: keep the last side there
			const float W = FMath::SmoothStep(0.15f, 0.5f, float(FVector::CrossProduct(PoleN, Axis).Size()));
			const FVector Mix = Want * W + Was * (1.0f - W);
			Want = Mix.IsNearlyZero() ? Was : PerpTo(Mix, Axis);
			if (bAdvance && SideDt > 0.0f)
			{
				// eased (30 ms) and no faster than 200 degrees a second
				const float Ang = FMath::Acos(FMath::Clamp(float(FVector::DotProduct(Was, Want)), -1.0f, 1.0f));
				const float Go = FMath::Min(Ang * (1.0f - FMath::Exp(-SideDt / 0.03f)), FMath::DegreesToRadians(200.0f) * SideDt);
				Kept = Ang > 1e-4f ? PerpTo(FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(Was, Want), Go / Ang).RotateVector(Was), Axis) : Want;
			}
			else
			{
				Kept = Was;
			}
		}
		OutSide = Kept;
		return Root + Axis * Along + Kept * Out;
	};
	const float LeanRad = FMath::DegreesToRadians(P.Lean);
	const float SideRad = FMath::DegreesToRadians(P.Side);     // a slip: the trunk bent to one side
	const FVector Spine = (Up * FMath::Cos(LeanRad) + Fw * FMath::Sin(LeanRad)) * FMath::Cos(SideRad) + Rt * FMath::Sin(SideRad);
	const float Turn = FMath::DegreesToRadians(-P.LeftFwd);
	const FVector Rs = Rt * FMath::Cos(Turn) + Fw * FMath::Sin(Turn);     // the shoulders' right
	const FVector Fs = FVector::CrossProduct(Rs, Up).GetSafeNormal();      // and their forward
	S.Pelvis = Pelvis;
	S.Spine = Spine;
	S.Rs = Rs;
	S.Fs = Fs;
	S.Waist = Pelvis + Spine * 18.0f;
	S.Chest = Pelvis + Spine * 36.0f;
	S.Neck = Pelvis + Spine * 52.0f;
	const float HeadRad = FMath::DegreesToRadians(P.Head);
	S.HeadUp = (Spine * FMath::Cos(HeadRad) + Fs * FMath::Sin(HeadRad)).GetSafeNormal();
	S.Head = S.Neck + S.HeadUp * 12.0f + Fs * 3.0f;
	S.Sh[0] = S.Chest + Spine * 12.0f - Rs * 19.0f;
	S.Sh[1] = S.Chest + Spine * 12.0f + Rs * 19.0f;
	S.Hip[0] = Pelvis - S.PelvisRt * 10.0f;
	S.Hip[1] = Pelvis + S.PelvisRt * 10.0f;

	// the arms by IK to the hand targets (left 0, right 1); elbows down and out
	S.Hand[0] = AtBody(P.L);
	S.Hand[1] = AtBody(P.R);
	if (P.Grab > 0.01f && Figures.IsValidIndex(F.Opp) && !Figures[F.Opp].GrabPoint.IsNearlyZero())
	{
		S.Hand[0] = FMath::Lerp(S.Hand[0], Figures[F.Opp].GrabPoint, FMath::Clamp(P.Grab, 0.0f, 1.0f));
	}
	for (int32 s = 0; s < 2; ++s)
	{
		const float Side = s == 0 ? -1.0f : 1.0f;
		S.Elbow[s] = Bend(S.Sh[s], S.Hand[s], 29.0f, 27.0f, -Up + Rt * (0.6f * Side) - Fw * 0.3f, F.ArmSide[s], S.ArmSide[s]);
	}
	S.Blade = (P.Blade.X * Fw - P.Blade.Y * Rt + P.Blade.Z * Up).GetSafeNormal();

	// shields: on the left forearm, facing forward, tipped by Tilt; dropped flat on the sand in an appeal
	S.bShieldDropped = F.Appeal.Value > 0.4f;
	S.ShieldC = S.bShieldDropped ? World(F, FVector(45, 40, 9)) : S.Hand[0] + Fs * 7.0f;
	const float TiltRad = FMath::DegreesToRadians(P.Tilt);
	S.ShieldU = S.bShieldDropped ? Fw : (Up * FMath::Cos(TiltRad) + Fs * FMath::Sin(TiltRad));
	S.ShieldR = S.bShieldDropped ? Rt : Rs;
	S.ShieldF = S.bShieldDropped ? Up : Fs;

	// below the waist: legs by IK to the feet (the right one kneeling in an appeal)
	for (int32 s = 0; s < 2; ++s)
	{
		const float Side = s == 0 ? -1.0f : 1.0f;
		const bool bKneeling = s == 1 && P.Kneel > 0.01f;
		const FFoot& Ft = F.Feet[s];
		if (bOldFeet)
		{
			S.Ankle[s] = FVector(Ft.Pos, 8.0f + Ft.Lift + (bKneeling ? 4.0f * P.Kneel : 0.0f));
			const FVector Pole = FMath::Lerp(Fw + Rt * (0.25f * Side), -Up + Fw * 0.4f, bKneeling ? P.Kneel : 0.0f);
			S.Knee[s] = Bend(S.Hip[s], S.Ankle[s], 44.0f, 43.0f, Pole, F.LegSide[s], S.LegSide[s]);
			S.Toe[s] = S.Ankle[s] + (Fw + Rt * (0.25f * Side)).GetSafeNormal() * 14.0f * (bKneeling ? 1.0f - 0.6f * P.Kneel : 1.0f) - Up * 4.0f;
			S.FootDir[s] = FVector(S.Toe[s] - S.Ankle[s]).GetSafeNormal2D();
			S.Ball[s] = FVector(S.Toe[s].X, S.Toe[s].Y, Ft.Lift);
			S.FootPitch[s] = bKneeling ? 55.0f * P.Kneel : 0.0f;
			S.Planted[s] = !Ft.Swinging();
			continue;
		}
		// the foot from the ball of the foot: heel up turns it about the ball (the toes stay down), toe up about the heel
		const FVector Dir = Fwd(Ft.Yaw);
		const float Pitch = bKneeling ? FMath::Lerp(Ft.Pitch, 55.0f, P.Kneel) : Ft.Pitch;
		const float PC = FMath::Cos(FMath::DegreesToRadians(Pitch)), PS = FMath::Sin(FMath::DegreesToRadians(Pitch));
		auto Turned = [&](float A, float B) { return Dir * (A * PC + B * PS) + Up * (-A * PS + B * PC); };
		const FVector Ball(Ft.Pos, Ft.Lift);
		if (Pitch >= 0.0f)
		{
			S.Ankle[s] = Ball + Turned(-12.0f, 8.0f);
			S.Toe[s] = Ball + Dir * 6.0f;
		}
		else
		{
			const FVector Heel = Ball - Dir * 18.0f;
			S.Ankle[s] = Heel + Turned(6.0f, 8.0f);
			S.Toe[s] = Heel + Turned(24.0f, 0.0f);
		}
		S.Ball[s] = Ball;
		S.FootDir[s] = Dir;
		S.FootPitch[s] = Pitch;
		S.Planted[s] = !Ft.Swinging() || Ft.U <= 0.0f || Ft.Kind == EStep::Pivot;
		// the knee over the toes
		const FVector Pole = FMath::Lerp((Dir + Fw).GetSafeNormal() + Rt * (0.12f * Side), -Up + Fw * 0.4f, bKneeling ? P.Kneel : 0.0f);
		S.Knee[s] = Bend(S.Hip[s], S.Ankle[s], 44.0f, 43.0f, Pole, F.LegSide[s], S.LegSide[s]);
	}
	S.bGait = F.bGait;
	S.Balance = int32(F.Balance);
	// where the other may take hold: over his shield's rim, or (no shield) his weapon wrist
	F.GrabPoint = bRet ? S.Hand[1] : S.ShieldC + S.ShieldU * 30.0f - S.ShieldF * 4.0f;
	S.Kneel = P.Kneel;
	S.Appeal = F.Appeal.Value;
	S.Rest = F.Rest.Value;
	S.Net = P.Net;
	S.Lean = P.Lean;
	S.Tilt = P.Tilt;
	S.bHasNet = F.bHasNet;
	S.NetFrom = F.NetFrom;
	S.NetAt = F.NetAt;
	S.NetTime = F.NetTime;
	(void)bRet;
}

bool AColosseumArena::GetSkel(int32 Index, FSkel& Out) const
{
	if (!bReady || !Figures.IsValidIndex(Index))
	{
		return false;
	}
	Joints(Figures[Index], Out);
	return true;
}

void AColosseumArena::SetMist(int32 Index, bool bOn, float Density, float Glow)
{
	if (!MistOn.IsValidIndex(Index))
	{
		return;
	}
	MistOn[Index] = bOn;
	const FFigure& F = Figures[Index];
	if (AStaticMeshActor* Q = F.Quad.Get())
	{
		Q->SetActorHiddenInGame(!bShown || !bOn);
	}
	if (UMaterialInstanceDynamic* Mist = F.Mist.Get())
	{
		if (Density >= 0.0f)
		{
			Mist->SetScalarParameterValue(TEXT("Density"), Density);
		}
		if (Glow >= 0.0f)
		{
			Mist->SetVectorParameterValue(TEXT("GhostGlow"), FLinearColor(0.8f * Glow, Glow, 1.4f * Glow));
		}
	}
}

void AColosseumArena::StartAtHome(int32 Bout)
{
	FBout& B = Bouts[FMath::Clamp(Bout, 0, Bouts.Num() - 1)];
	bSaluting = false;
	B.Mid = B.MidGoal = B.Home;
	B.Gap = B.GapGoal = B.Range;
	const FVector2D Line(FMath::Cos(B.Orbit), FMath::Sin(B.Orbit));
	FFigure* Fig[2] = {&Figures[B.A], &Figures[B.B]};
	for (int32 s = 0; s < 2; ++s)
	{
		FFigure& F = *Fig[s];
		F.Pos = F.Goal = B.Mid + Line * (B.Gap * (s == 0 ? -0.5f : 0.5f));
		F.Vel = FVector2D::ZeroVector;
		F.bFeetKnown = false;
		F.Salute.Set(0.0f);
	}
	Fig[0]->Yaw = Fig[0]->GoalYaw = YawTo(Fig[0]->Pos, Fig[1]->Pos);
	Fig[1]->Yaw = Fig[1]->GoalYaw = YawTo(Fig[1]->Pos, Fig[0]->Pos);
	B.Phase = EPhase::Circle;
	B.PhaseTime = 0.0f;
	B.PhaseLength = 1.5f;
}

bool AColosseumArena::ForceMove(int32 Bout, int32 Who, const FString& Name, bool bDown, float PushScale)
{
	FBout& B = Bouts[FMath::Clamp(Bout, 0, Bouts.Num() - 1)];
	FFigure& Att = Figures[Who == 0 ? B.A : B.B];
	for (const FMove& M : Attacks.FindChecked(Att.Kind))
	{
		if (M.Name == Name)
		{
			Figures[B.A].Rest.Target = Figures[B.B].Rest.Target = 0.0f;
			B.Attacker = Who;
			B.Next = &M;
			B.MovesLeft = 0;
			B.bForceHit = bDown;
			B.ForcePush = PushScale;
			B.Phase = EPhase::Close;
			B.PhaseTime = 0.0f;
			B.GapGoal = M.Gap;
			return true;
		}
	}
	UE_LOG(LogTemp, Warning, TEXT("Colosseum: no move %s"), *Name);
	return false;
}

int32 AColosseumArena::GetBoutPhase(int32 Bout) const
{
	return Bouts.IsValidIndex(Bout) ? int32(Bouts[Bout].Phase) : -1;
}

FString AColosseumArena::GetActionName(int32 Index) const
{
	return Figures.IsValidIndex(Index) && Figures[Index].Action ? Figures[Index].Action->Name : FString();
}

void AColosseumArena::Build(const FFigure& F, TArray<FPrim>& Out) const
{
	auto Add = [&Out](const FVector& A, const FVector& B, float RA, float RB) { Out.Add({A, B, RA, RB}); };
	FSkel J;
	Joints(F, J);
	const FPose& P = F.Shown;
	const EKind K = F.Kind;
	const bool bRet = K == EKind::Retiarius;
	const FVector Fw = J.Fw, Rt = J.Rt;
	const FVector Pelvis = J.Pelvis, Spine = J.Spine, Rs = J.Rs, Fs = J.Fs;
	const FVector Waist = J.Waist, Chest = J.Chest, Neck = J.Neck, HeadUp = J.HeadUp, Head = J.Head;
	const FVector Sh[2] = {J.Sh[0], J.Sh[1]};
	const FVector ShMid = 0.5 * (Sh[0] + Sh[1]);
	const FVector HipJ[2] = {J.Hip[0], J.Hip[1]};

	// head and helmet
	switch (K)
	{
	case EKind::Murmillo:        // brimmed, with the tall fish crest
		Add(Head, Head, 14.5f, 14.5f);
		Add(Head + HeadUp * 11.0f - Fs * 11.0f, Head + HeadUp * 18.0f + Fs * 5.0f, 4.5f, 3.5f);
		Add(Head - HeadUp * 5.0f - Rs * 15.0f, Head - HeadUp * 5.0f + Rs * 15.0f, 3.5f, 3.5f);
		break;
	case EKind::Thraex:          // brimmed, the griffin crest curving forward to its head
		Add(Head, Head, 14.5f, 14.5f);
		Add(Head + HeadUp * 11.0f - Fs * 7.0f, Head + HeadUp * 20.0f + Fs * 9.0f, 3.5f, 4.5f);
		Add(Head + HeadUp * 20.0f + Fs * 11.0f, Head + HeadUp * 17.0f + Fs * 15.0f, 4.0f, 2.5f);
		Add(Head - HeadUp * 5.0f - Rs * 15.0f, Head - HeadUp * 5.0f + Rs * 15.0f, 3.5f, 3.5f);
		break;
	case EKind::Hoplomachus:     // brimmed, a low crest and two tall feathers
		Add(Head, Head, 14.5f, 14.5f);
		Add(Head + HeadUp * 12.0f - Fs * 6.0f, Head + HeadUp * 16.0f + Fs * 6.0f, 3.0f, 3.0f);
		for (int32 s = -1; s <= 1; s += 2)
		{
			Add(Head + Rs * (9.0f * s) + HeadUp * 8.0f, Head + Rs * (10.0f * s) + HeadUp * 32.0f - Fs * 3.0f, 1.8f, 1.0f);
		}
		Add(Head - HeadUp * 5.0f - Rs * 15.0f, Head - HeadUp * 5.0f + Rs * 15.0f, 3.5f, 3.5f);
		break;
	case EKind::Secutor:         // the smooth egg, a low fin on top
		Add(Head - Fs * 2.0f - HeadUp * 2.0f, Head + HeadUp * 6.0f + Fs * 3.0f, 15.5f, 15.0f);
		Add(Head + HeadUp * 14.0f - Fs * 10.0f, Head + HeadUp * 18.0f + Fs * 4.0f, 2.5f, 2.0f);
		break;
	case EKind::Provocator:      // visored, a guard down the neck, no crest
		Add(Head, Head, 14.5f, 14.5f);
		Add(Head - Fs * 9.0f - HeadUp * 8.0f, Head - Fs * 12.0f - HeadUp * 15.0f, 7.0f, 6.0f);
		break;
	case EKind::Retiarius:       // bareheaded; the galerus rises from the left shoulder beside the neck
		Add(Head, Head, 10.5f, 10.5f);
		Add(Sh[0] + Up * 4.0f - Rs * 3.0f, Sh[0] + Up * 24.0f - Rs * 9.0f, 7.0f, 5.0f);
		break;
	}
	Add(Neck, Head - HeadUp * 6.0f, 7.5f, 7.5f);
	Add(FMath::Lerp(Sh[0], ShMid, 0.2f), FMath::Lerp(Sh[1], ShMid, 0.2f), 8.5f, 8.5f);
	Add(ShMid - Spine * 3.0f, Chest, 15.0f, 17.0f);
	Add(Chest, Waist, 17.0f, 14.0f);
	Add(Waist, Pelvis, 14.0f, 15.5f);
	if (K == EKind::Provocator)      // the crescent breastplate
	{
		Add(Chest + Fs * 13.0f + Spine * 8.0f - Rs * 11.0f, Chest + Fs * 13.0f + Spine * 8.0f + Rs * 11.0f, 7.0f, 7.0f);
	}

	// the arms by IK to the hand targets (left 0, right 1); elbows down and out
	const FVector Hand[2] = {J.Hand[0], J.Hand[1]};
	for (int32 s = 0; s < 2; ++s)
	{
		const FVector Elbow = J.Elbow[s];
		const bool bManica = bRet ? s == 0 : s == 1;   // the padded sleeve on the weapon arm (the retiarius: the left)
		const float M = bManica ? 1.3f : 1.0f;
		Add(Sh[s], Elbow, 6.5f * M, 5.5f * M);
		Add(Elbow, Hand[s], 5.5f * M, 4.5f * M);
		Add(Hand[s], Hand[s], 5.0f, 5.0f);
	}
	if (F.Appeal.Value > 0.6f)       // the raised finger
	{
		Add(Hand[0], Hand[0] + Up * 10.0f, 1.8f, 1.4f);
	}

	// weapons
	const FVector BladeW = J.Blade;
	switch (K)
	{
	case EKind::Murmillo:
	case EKind::Secutor:
	case EKind::Provocator:          // the gladius
		Add(Hand[1] + BladeW * 7.0f, Hand[1] + BladeW * 52.0f, 3.0f, 2.0f);
		break;
	case EKind::Thraex:              // the sica, bent
	{
		const FVector Perp = (Up - BladeW * FVector::DotProduct(Up, BladeW)).GetSafeNormal();
		const FVector Bend = Hand[1] + BladeW * 26.0f;
		Add(Hand[1] + BladeW * 6.0f, Bend, 2.8f, 2.6f);
		Add(Bend, Bend + (BladeW - Perp * 0.9f).GetSafeNormal() * 22.0f, 2.6f, 2.0f);
		break;
	}
	case EKind::Hoplomachus:         // the spear, gripped 65 cm from its butt
		Add(Hand[1] - BladeW * 65.0f, Hand[1] + BladeW * 120.0f, 2.2f, 2.0f);
		Add(Hand[1] + BladeW * 118.0f, Hand[1] + BladeW * 140.0f, 3.6f, 0.8f);
		break;
	case EKind::Retiarius:           // the trident: in the left hand while he holds the net, in both after
	{
		FVector Butt, Dir;
		if (P.Net < 0.5f)
		{
			Dir = BladeW;
			Butt = Hand[0] - Dir * 40.0f;
		}
		else
		{
			Dir = (Hand[0] - Hand[1]).GetSafeNormal();
			Butt = Hand[1] - Dir * 30.0f;
		}
		const FVector Tip = Butt + Dir * 160.0f;
		Add(Butt, Tip, 2.2f, 2.0f);
		const FVector Side = FVector::CrossProduct(Dir, Up).GetSafeNormal();
		for (int32 k = -1; k <= 1; ++k)
		{
			Add(Tip + Side * (6.0f * k), Tip + Dir * 20.0f + Side * (6.5f * k), 1.6f, 1.0f);
		}
		Add(Tip - Side * 6.0f, Tip + Side * 6.0f, 1.6f, 1.6f);
		// the net: gathered in the right hand, or flying, spread over the other, or lying on the sand
		if (F.bHasNet)
		{
			Add(Hand[1], Hand[1] - Up * 26.0f + Fw * 4.0f, 8.0f, 10.0f);
		}
		else
		{
			const float Fly = FMath::Clamp(F.NetTime / 0.45f, 0.0f, 1.0f);
			const bool bOn = F.NetAt.Z > 50.0;
			const FVector C = FMath::Lerp(F.NetFrom, F.NetAt, Smooth(Fly)) + Up * (FMath::Sin(UE_PI * Fly) * 50.0f);
			const float Rad = FMath::Lerp(20.0f, bOn ? 70.0f : 95.0f, Smooth(Fly));
			const float Drape = bOn ? 45.0f * Fly : 2.0f;      // hanging down round him, or flat
			for (int32 k = 0; k < 6; ++k)
			{
				const float A0 = UE_TWO_PI * k / 6.0f, A1 = UE_TWO_PI * (k + 1) / 6.0f;
				const FVector E0 = C + FVector(FMath::Cos(A0), FMath::Sin(A0), 0.0) * Rad - Up * Drape;
				const FVector E1 = C + FVector(FMath::Cos(A1), FMath::Sin(A1), 0.0) * Rad - Up * Drape;
				Add(E0, E1, 2.5f, 2.5f);
				if (k % 2 == 0)
				{
					Add(C, E0, 2.0f, 2.0f);
				}
			}
		}
		break;
	}
	}

	// shields: on the left forearm, facing forward, tipped by Tilt; dropped flat on the sand in an appeal
	const FVector C = J.ShieldC, SU = J.ShieldU, SR = J.ShieldR, SF = J.ShieldF;
	switch (K)
	{
	case EKind::Murmillo:
	case EKind::Secutor:             // the curved scutum, knee to shoulder
		for (int32 k = -1; k <= 1; ++k)
		{
			const FVector Col = C + SR * (20.0f * k) - SF * (6.0f * FMath::Abs(k));
			Add(Col - SU * 48.0f, Col + SU * 48.0f, 9.0f, 9.0f);
		}
		break;
	case EKind::Provocator:          // rectangular, flatter
		for (int32 k = -1; k <= 1; ++k)
		{
			const FVector Col = C + SR * (18.0f * k) - SF * (3.0f * FMath::Abs(k));
			Add(Col - SU * 45.0f, Col + SU * 45.0f, 8.5f, 8.5f);
		}
		break;
	case EKind::Thraex:              // the small square parmula
		for (int32 k = -1; k <= 1; k += 2)
		{
			Add(C + SR * (12.0f * k) - SU * 22.0f, C + SR * (12.0f * k) + SU * 22.0f, 11.0f, 11.0f);
		}
		break;
	case EKind::Hoplomachus:         // the small round shield
		Add(C - SU * 16.0f, C + SU * 16.0f, 14.0f, 14.0f);
		Add(C - SR * 14.0f - SU * 9.0f, C - SR * 14.0f + SU * 9.0f, 11.0f, 11.0f);
		Add(C + SR * 14.0f - SU * 9.0f, C + SR * 14.0f + SU * 9.0f, 11.0f, 11.0f);
		break;
	default:
		break;
	}

	// below the waist: legs by IK to the feet (the right one kneeling in an appeal), hips, the loincloth
	for (int32 s = 0; s < 2; ++s)
	{
		const float Side = s == 0 ? -1.0f : 1.0f;
		const FVector Ankle = J.Ankle[s], Knee = J.Knee[s], Toe = J.Toe[s];
		const bool bFrontGreave = K == EKind::Murmillo || K == EKind::Secutor || K == EKind::Provocator;
		const bool bGreave = K == EKind::Thraex || K == EKind::Hoplomachus || (bFrontGreave && s == 0);
		const float Thigh = (K == EKind::Thraex || K == EKind::Hoplomachus) ? 11.0f : 9.5f;    // quilted leggings
		Add(HipJ[s], Knee, Thigh, Thigh - 2.0f);
		Add(Knee, Ankle, bGreave ? 8.5f : 6.5f, bGreave ? 7.0f : 5.0f);
		Add(Ankle, Toe, 5.0f, 4.0f);
	}
	Add(HipJ[0], HipJ[1], 14.0f, 14.0f);
	Add(Pelvis + Fw * 6.0f, Pelvis + Fw * 9.0f - Up * 20.0f, 9.0f, 7.0f);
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
	Clock += Dt;
	TickProgramme(Dt);
	for (FBout& B : Bouts)
	{
		DirectBout(B, Dt);
	}
	if (bSaluting)
	{
		// hold each fighter at his place in the line
		for (int32 Slot = 0; Slot < 4; ++Slot)
		{
			const FBout& B = Bouts[LineOrder[Slot]];
			Figures[B.A].Goal = LinePlace(Slot, 0);
			Figures[B.B].Goal = LinePlace(Slot, 1);
		}
	}
	for (FFigure& F : Figures)
	{
		Animate(F, Dt);
		Move(F, Dt);
		StepFeet(F, Dt);
		MoveBody(F, Dt);
	}
	// -ColosseumRunLog: every frame of a walk or run, for checking the gait (speed, pelvis, both knees' bend, and each
	// foot's ankle behind the pelvis as it leaves the ground)
	static const bool bRunLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumRunLog"));
	if (bRunLog)
	{
		for (int32 i = 0; i < Figures.Num(); ++i)
		{
			const FFigure& F = Figures[i];
			if (!F.bGait)
			{
				continue;
			}
			FSkel S;
			Joints(F, S);
			FString Line = FString::Printf(TEXT("RunLog t=%.3f fig %d speed %.0f pelvisz %.1f"), Clock, i, F.Vel.Size(), S.Pelvis.Z);
			for (int32 s = 0; s < 2; ++s)
			{
				const FFoot& Ft = F.Feet[s];
				const float Knee = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(FVector::DotProduct((S.Hip[s] - S.Knee[s]).GetSafeNormal(), (S.Ankle[s] - S.Knee[s]).GetSafeNormal())), -1.0f, 1.0f)));
				const float Behind = -float(FVector2D::DotProduct(FVector2D(S.Ankle[s]) - FVector2D(S.Pelvis), F.Vel.GetSafeNormal()));
				const bool bLift = Ft.Swinging() && Ft.Kind == EStep::Gait && Ft.U > 0.0f && Ft.U * Ft.Dur <= Dt + 1e-4f;
				const float Over = FMath::Max(0.0f, float(FVector::Dist(S.Hip[s], S.Ankle[s])) - 87.0f);   // past the leg's reach
				Line += FString::Printf(TEXT(" f%d planted %d knee %.0f behind %.0f lift %d over %.1f"), s, int32(!Ft.Swinging()), Knee, Behind, int32(bLift), Over);
			}
			UE_LOG(LogTemp, Display, TEXT("%s"), *Line);
		}
	}
	// -ColosseumArenaLog: once a second, where each bout and figure is (Blender metres: x, -y), against what is drawn
	static const bool bLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumArenaLog"));
	static const float LogRate = [] { float R = 2.0f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumArenaLogRate="), R); return R; }();
	if (bLog && FMath::FloorToInt(Clock * LogRate) != FMath::FloorToInt((Clock - Dt) * LogRate))
	{
		auto Bl = [](const FVector& V) { return FString::Printf(TEXT("(%.1f %.1f %.1f)"), V.X / 100.0, -V.Y / 100.0, V.Z / 100.0); };
		for (int32 b = 0; b < Bouts.Num(); ++b)
		{
			const FBout& B = Bouts[b];
			UE_LOG(LogTemp, Display, TEXT("ArenaLog t=%.0f bout %d phase %d mid %s home %s centre %s gap %.0f %s dt %.4f"), Clock, b, int32(B.Phase),
				*Bl(FVector(B.Mid, 0.0)), *Bl(FVector(B.Home, 0.0)), *Bl(GetFightCentre(b)), B.Gap, *GetName(), Dt);
		}
		for (int32 i = 0; i < Figures.Num(); ++i)
		{
			const FFigure& F = Figures[i];
			const AStaticMeshActor* Q = F.Quad.Get();
			const AGhostGladiator* G = Bodies.IsValidIndex(i) ? Bodies[i].Get() : nullptr;
			FVector2D Screen(-1, -1);
			APlayerController* PC = GetWorld()->GetFirstPlayerController();
			if (PC)
			{
				PC->ProjectWorldLocationToScreen(FVector(F.Pos, 100.0), Screen);
			}
			UE_LOG(LogTemp, Display, TEXT("ArenaLog t=%.0f fig %d pos %s goal %s vel %.0f feet %.0f %.0f u %.2f %.2f %d %d pelvis %.0f quad %s body %s hidden %d bodyhidden %d screen %.0f %.0f cam %s look %s"), Clock, i, *Bl(FVector(F.Pos, 0.0)),
				*Bl(FVector(F.Goal, 0.0)), F.Vel.Size(), FVector2D::Distance(F.Feet[0].Pos, F.Body), FVector2D::Distance(F.Feet[1].Pos, F.Body), F.Feet[0].U, F.Feet[1].U, int32(F.Feet[0].Kind), int32(F.Feet[1].Kind), FVector2D::Distance(F.Body, F.Pos), Q ? *Bl(Q->GetActorLocation()) : TEXT("-"),
				G && G->GetBody() ? *Bl(G->GetBody()->Bounds.Origin) : TEXT("-"), Q ? int32(Q->IsHidden()) : -1, G ? int32(G->IsHidden()) : -1, Screen.X, Screen.Y,
				PC && PC->PlayerCameraManager ? *Bl(PC->PlayerCameraManager->GetCameraLocation()) : TEXT("-"),
				PC && PC->PlayerCameraManager ? *Bl(PC->PlayerCameraManager->GetCameraLocation() + PC->PlayerCameraManager->GetCameraRotation().Vector() * 1000.0) : TEXT("-"));
		}
	}
	// the crowd: excitement dies away over a few seconds; a wave runs round and fades
	Excitement = FMath::Max(0.1f, Excitement - Dt * Excitement * 0.15f);
	if (WaveStrength > 0.0f)
	{
		WaveAngle = FMath::UnwindRadians(WaveAngle + 0.55f * Dt);
		WaveStrength = FMath::Max(0.0f, WaveStrength - Dt / 14.0f);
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
			UE_LOG(LogTemp, Warning, TEXT("Colosseum: figure %d has %d capsules, %d drawn"), g, Prims.Num(), MaxPrims);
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
