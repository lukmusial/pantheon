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
#include "Misc/Crc.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "TextureResource.h"

namespace
{
	constexpr int32 MaxPrims = 40;        // M_GhostMist reads at most 40 capsules a row (material_lib.GHOST_MIST_HLSL)
	constexpr int32 NumFigures = 8;
	constexpr float Pad = 16.0f;          // how far the mist reaches beyond the capsules: HaloReach + BodyNoise, as set below
	const FVector Up(0.0, 0.0, 1.0);
	// where a sword struck from the hand comes to rest, off the place a disarmed man gets up onto his right knee (x
	// ahead, y to his left), and where his rise reaches down to take it up
	const FVector2D DisarmRestOff(34.0, -30.0);
	const TCHAR* PlanePath = TEXT("/Engine/BasicShapes/Plane.Plane");
	const TCHAR* MistPath = TEXT("/Game/Runtime/M_GhostMist.M_GhostMist");

	// the emperor's box: the south one of the two on the short axis (bay 60); Unreal cm, Blender (0, -27)
	const FVector2D ImperialBox(0.0, 2700.0);
	// the salute line before the box, west to east: the net fighter's pair, the lead pair, the hoplomachus's pair,
	// the provocatores; each fighter two metres from the next
	const int32 LineOrder[4] = {1, 0, 2, 3};
	FVector2D LinePlace(int32 Slot, int32 Side) { return FVector2D(-700.0f + 200.0f * (2 * Slot + Side), 1450.0f); }
	/** The quarter turn that ends a pair's way to their place: its radius along their way and across it (cm; each man comes in from that far outside his place), and how fast they go at its end (cm/s). */
	constexpr float ArcRadius = 130.0f;
	constexpr float ArcSide = 60.0f;
	constexpr float ArcOut = 40.0f;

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
	constexpr int32 Channels = 25;
	void ToRow(const AColosseumArena::FPose& P, float* O)
	{
		const float V[Channels] = {P.PelvisZ, P.Lunge, P.Front, P.Rear, P.Lean, P.LeftFwd, P.Head, P.Kneel, float(P.R.X), float(P.R.Y), float(P.R.Z),
			float(P.L.X), float(P.L.Y), float(P.L.Z), float(P.Blade.X), float(P.Blade.Y), float(P.Blade.Z), P.Tilt, P.Net, P.Grab, P.Side,
			P.Lat, P.Aside, P.Toe, P.Kick};
		FMemory::Memcpy(O, V, sizeof(V));
	}
	AColosseumArena::FPose FromRow(const float* V)
	{
		AColosseumArena::FPose P;
		P.PelvisZ = V[0]; P.Lunge = V[1]; P.Front = V[2]; P.Rear = V[3]; P.Lean = V[4]; P.LeftFwd = V[5]; P.Head = V[6]; P.Kneel = V[7];
		P.R = FVector(V[8], V[9], V[10]); P.L = FVector(V[11], V[12], V[13]); P.Blade = FVector(V[14], V[15], V[16]); P.Tilt = V[17]; P.Net = V[18]; P.Grab = V[19]; P.Side = V[20];
		P.Lat = V[21]; P.Aside = V[22]; P.Toe = V[23]; P.Kick = V[24];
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

	// ----------------------------------------------------------------------
	// The contact solve's shapes (SolveContact): each man as capsules round his joints, his shield as five slabs across
	// its curve and a boss, his weapon as one to three thin capsules. Sizes are those of the drawn body (the MetaHuman
	// male scaled to the figure's leg: head bone 64 cm above the hips, the helmet's top 22 cm above that) and of the
	// kit's meshes (blender/gladiator_kit/bl_kit_more.py), a little generous where a capsule is rounder than the shape.
	using EKind = AColosseumArena::EKind;
	enum EPart : uint8 { PHead, PCrest, PTrunk, PChest, PUpperL, PUpperR, PForeL, PForeR, PFistL, PFistR, PThighL, PThighR, PShinL, PShinR, PFootL, PFootR,
		PWeapon, PBoss };
	struct FCap { FVector A, B; float R; uint8 Part; };
	/** A box: middle, axes (X the face's normal, Y across the shield to its right, Z up it), half sizes. */
	struct FSlab { FVector C, X, Y, Z, H; };
	struct FShape
	{
		TArray<FCap, TInlineAllocator<24>> Caps;
		TArray<FSlab, TInlineAllocator<5>> Slabs;
		FVector Centre = FVector::ZeroVector;
		float Radius = 0.0f;                     // everything of him is within this of Centre
	};
	/** The held shield's board by type: half width, half height, how far its edges curve back, its thickness (cm), and
	 * its boss: how far forward of the face its middle is, its half length across, its radius. */
	struct FBoard { float W, H, Sag, Thick, BossF, BossW, BossR; };
	bool BoardOf(EKind K, FBoard& Out)
	{
		switch (K)
		{
		case EKind::Murmillo: case EKind::Secutor: Out = {32.0f, 51.0f, 8.5f, 1.2f, 3.5f, 4.0f, 5.0f}; return true;
		case EKind::Provocator: Out = {31.0f, 45.0f, 9.0f, 1.4f, 1.0f, 2.0f, 4.0f}; return true;
		case EKind::Thraex: Out = {26.0f, 29.0f, 2.5f, 1.2f, 1.5f, 1.5f, 3.0f}; return true;
		case EKind::Hoplomachus: Out = {22.0f, 22.0f, 7.0f, 0.6f, 0.5f, 0.5f, 2.0f}; return true;
		default: return false;
		}
	}
	constexpr float GripBack = 5.0f;          // the shield's grip bar behind the middle of its face: in the fist
	/** The blade's point from the middle of the fist (cm): along the blade and towards its inner edge (the sica's curve). */
	FVector2D TipOf(EKind K)
	{
		switch (K)
		{
		case EKind::Thraex: return FVector2D(38.2f, 7.8f);       // the sica: 34 cm along its curve
		case EKind::Hoplomachus: return FVector2D(132.0f, 0.0f); // the spear
		case EKind::Retiarius: return FVector2D(171.0f, 0.0f);   // the trident, from the right hand's grip
		default: return FVector2D(46.5f, 0.0f);                  // the gladius: a 40 cm blade beyond the guard
		}
	}

	/** The nearest points of two segments. */
	void SegSeg(const FVector& P1, const FVector& Q1, const FVector& P2, const FVector& Q2, FVector& C1, FVector& C2)
	{
		const FVector D1 = Q1 - P1, D2 = Q2 - P2, R = P1 - P2;
		const float A = float(D1 | D1), E = float(D2 | D2), F = float(D2 | R);
		float S = 0.0f, T = 0.0f;
		if (A < 1e-6f && E < 1e-6f) { C1 = P1; C2 = P2; return; }
		if (A < 1e-6f) { T = FMath::Clamp(F / E, 0.0f, 1.0f); }
		else
		{
			const float C = float(D1 | R);
			if (E < 1e-6f) { S = FMath::Clamp(-C / A, 0.0f, 1.0f); }
			else
			{
				const float B = float(D1 | D2), Den = A * E - B * B;
				S = Den > 1e-6f ? FMath::Clamp((B * F - C * E) / Den, 0.0f, 1.0f) : 0.0f;
				T = (B * S + F) / E;
				if (T < 0.0f) { T = 0.0f; S = FMath::Clamp(-C / A, 0.0f, 1.0f); }
				else if (T > 1.0f) { T = 1.0f; S = FMath::Clamp((B - C) / A, 0.0f, 1.0f); }
			}
		}
		C1 = P1 + D1 * S;
		C2 = P2 + D2 * T;
	}

	/** Signed distance from P to a box (below 0 inside), and the outward direction there. */
	float SlabDist(const FSlab& B, const FVector& P, FVector& N)
	{
		const FVector D = P - B.C;
		const float L[3] = {float(D | B.X), float(D | B.Y), float(D | B.Z)};
		const FVector Ax[3] = {B.X, B.Y, B.Z};
		float Q[3];
		bool bOut = false;
		for (int32 i = 0; i < 3; ++i)
		{
			Q[i] = FMath::Abs(L[i]) - B.H[i];
			bOut |= Q[i] > 0.0f;
		}
		if (bOut)
		{
			FVector O = FVector::ZeroVector;
			for (int32 i = 0; i < 3; ++i)
			{
				O += Ax[i] * (FMath::Max(Q[i], 0.0f) * (L[i] < 0.0f ? -1.0f : 1.0f));
			}
			const float Len = float(O.Size());
			N = O / FMath::Max(Len, 1e-4f);
			return Len;
		}
		int32 k = Q[0] > Q[1] ? (Q[0] > Q[2] ? 0 : 2) : (Q[1] > Q[2] ? 1 : 2);
		N = Ax[k] * (L[k] < 0.0f ? -1.0f : 1.0f);
		return Q[k];
	}

	/** A capsule against a box: the least signed distance along its axis (convex in the parameter: a ternary search). */
	float CapSlab(const FCap& C, const FSlab& B, FVector& N, FVector& At)
	{
		float Lo = 0.0f, Hi = 1.0f;
		FVector Dummy;
		for (int32 i = 0; i < 10; ++i)
		{
			const float M1 = Lo + (Hi - Lo) / 3.0f, M2 = Hi - (Hi - Lo) / 3.0f;
			if (SlabDist(B, FMath::Lerp(C.A, C.B, M1), Dummy) < SlabDist(B, FMath::Lerp(C.A, C.B, M2), Dummy)) Hi = M2; else Lo = M1;
		}
		At = FMath::Lerp(C.A, C.B, 0.5f * (Lo + Hi));
		return SlabDist(B, At, N) - C.R;
	}

	/** Capsule against capsule: the gap between their surfaces, and the direction from the second to the first. */
	float CapCap(const FCap& C1, const FCap& C2, FVector& N, FVector& At1)
	{
		FVector P1, P2;
		SegSeg(C1.A, C1.B, C2.A, C2.B, P1, P2);
		const FVector D = P1 - P2;
		const float L = float(D.Size());
		N = L > 1e-4f ? D / L : FVector::UpVector;
		At1 = P1;
		return L - C1.R - C2.R;
	}

	/** A slab's edges and middle lines as thin capsules (a board against a board). */
	void SlabWires(const FSlab& B, TArray<FCap, TInlineAllocator<8>>& Out)
	{
		const float T = B.H.X;
		for (float y : {-1.0f, 1.0f})
		{
			Out.Add({B.C + B.Y * (y * B.H.Y) - B.Z * B.H.Z, B.C + B.Y * (y * B.H.Y) + B.Z * B.H.Z, T, PBoss});
		}
		for (float z : {-1.0f, 0.0f, 1.0f})
		{
			Out.Add({B.C - B.Y * B.H.Y + B.Z * (z * B.H.Z), B.C + B.Y * B.H.Y + B.Z * (z * B.H.Z), T, PBoss});
		}
	}

	/** Everything of a man that can meet another, as posed (S); his weapon's shape is his type's. */
	void BuildShape(const AColosseumArena::FSkel& S, FShape& Out)
	{
		Out.Caps.Reset();
		Out.Slabs.Reset();
		const EKind K = S.Kind;
		const bool bRet = K == EKind::Retiarius;
		const FVector Fwd = S.Fs;
		// the head in its helmet (the bare head of the net fighter), the brim's reach in the radius; the crest above it
		const float HeadR = bRet ? 11.0f : K == EKind::Murmillo ? 14.5f : K == EKind::Thraex || K == EKind::Hoplomachus ? 13.5f : 12.5f;
		// (the helmets reach 12 cm below the head bone: their cheek guards and neck flare; measured on the kit)
		Out.Caps.Add({S.Head + S.HeadUp * 2.0f + Fwd * 2.0f, S.Head + S.HeadUp * 9.0f + Fwd * 1.0f, HeadR, PHead});
		if (K == EKind::Murmillo || K == EKind::Thraex || K == EKind::Hoplomachus)
		{
			Out.Caps.Add({S.Head + S.HeadUp * 21.0f - Fwd * 8.0f, S.Head + S.HeadUp * (K == EKind::Thraex ? 26.0f : 28.0f) + Fwd * 6.0f, 3.5f, PCrest});
		}
		// the trunk: pelvis to chest on the spine, and across the chest below the shoulders
		Out.Caps.Add({S.Pelvis + S.Spine * 2.0f, S.Chest + S.Spine * 6.0f, 13.5f, PTrunk});
		const FVector ChestC = S.Chest + S.Spine * 6.0f;
		Out.Caps.Add({ChestC - S.Rs * 9.0f, ChestC + S.Rs * 9.0f, 10.5f, PChest});
		// arms (the manica makes the sword arm, or the net fighter's left, a little thicker), legs, feet
		for (int32 s = 0; s < 2; ++s)
		{
			const bool bManica = bRet ? s == 0 : s == 1;
			Out.Caps.Add({S.Sh[s], S.Elbow[s], bManica ? 6.5f : 6.0f, uint8(PUpperL + s)});
			Out.Caps.Add({S.Elbow[s], S.Hand[s], bManica ? 5.5f : 4.8f, uint8(PForeL + s)});
			Out.Caps.Add({S.Hand[s], S.Hand[s], 4.8f, uint8(PFistL + s)});
			const bool bQuilt = K == EKind::Thraex || K == EKind::Hoplomachus;
			Out.Caps.Add({S.Hip[s], S.Knee[s], bQuilt ? 9.5f : 8.5f, uint8(PThighL + s)});
			Out.Caps.Add({S.Knee[s], S.Ankle[s], bRet ? 5.8f : 6.8f, uint8(PShinL + s)});
			Out.Caps.Add({S.Ankle[s] - Up * 3.0f, S.Toe[s] - Up * 1.0f, 4.0f, uint8(PFootL + s)});
		}
		// the weapon, along the figure's blade from the fist (the trident with the net: from its forward grip in the
		// left fist, 60 cm up the shaft from the rear grip; in both hands: from the right fist towards the left)
		const FVector Edge = S.BladeEdge;
		if (S.bWeaponLoose)
		{
			// (struck from his hand: it is on the sand, no part of him)
		}
		else if (bRet)
		{
			const bool bTwo = S.Net >= 0.5f;
			const FVector Axis = bTwo ? (S.Hand[0] - S.Hand[1]).GetSafeNormal() : S.Blade;
			const FVector Origin = bTwo ? S.Hand[1] : S.Hand[0] - Axis * 60.0f;
			Out.Caps.Add({Origin - Axis * 12.0f, Origin + Axis * 150.0f, 1.6f, PWeapon});
			Out.Caps.Add({Origin + Axis * 152.0f, Origin + Axis * 171.0f, 4.0f, PWeapon});
		}
		else if (K == EKind::Hoplomachus)
		{
			Out.Caps.Add({S.Hand[1] - S.Blade * 65.0f, S.Hand[1] + S.Blade * 107.0f, 1.4f, PWeapon});
			Out.Caps.Add({S.Hand[1] + S.Blade * 107.0f, S.Hand[1] + S.Blade * 130.0f, 2.0f, PWeapon});
		}
		else if (K == EKind::Thraex)
		{
			// the sica: 13 cm straight beyond the guard, then curving 45 degrees towards its inner edge
			auto P = [&](float X, float E) { return S.Hand[1] + S.Blade * X + Edge * E; };
			Out.Caps.Add({P(6.0f, 0.0f), P(19.0f, 0.0f), 1.5f, PWeapon});
			Out.Caps.Add({P(19.0f, 0.0f), P(29.5f, 2.0f), 1.3f, PWeapon});
			Out.Caps.Add({P(29.5f, 2.0f), P(38.2f, 7.8f), 0.9f, PWeapon});
		}
		else
		{
			Out.Caps.Add({S.Hand[1] + S.Blade * 6.0f, S.Hand[1] + S.Blade * 46.5f, 1.4f, PWeapon});
		}
		// the shield: five slabs across its curved board, and the boss
		FBoard Bd;
		if (!S.bShieldDropped && BoardOf(K, Bd))
		{
			const FVector F = S.ShieldF.GetSafeNormal(), U = S.ShieldU.GetSafeNormal(), R = FVector::CrossProduct(U, F).GetSafeNormal();
			for (int32 i = 0; i < 5; ++i)
			{
				const float Y0 = -Bd.W + 2.0f * Bd.W * i / 5.0f, Y1 = Y0 + 2.0f * Bd.W / 5.0f;
				auto Face = [&Bd](float Y) { return -Bd.Sag * FMath::Square(Y / Bd.W); };
				const float Front = FMath::Max(Face(Y0), Face(Y1)) + 0.5f;                       // the rim stands a little proud
				const float Back = FMath::Min(Face(Y0), Face(Y1)) - Bd.Thick - 0.5f;
				FSlab Sl;
				Sl.C = S.ShieldC + F * (0.5f * (Front + Back)) + R * (0.5f * (Y0 + Y1));
				Sl.X = F; Sl.Y = R; Sl.Z = U;
				Sl.H = FVector(0.5f * (Front - Back), 0.5f * (Y1 - Y0) + (i == 0 || i == 4 ? 0.5f : 0.0f), Bd.H + 1.0f);   // the rim's roll round the edge
				if (i == 0 || i == 4)
				{
					Sl.C += R * (i == 0 ? -0.5f : 0.5f);
				}
				Out.Slabs.Add(Sl);
			}
			Out.Caps.Add({S.ShieldC + F * Bd.BossF - R * Bd.BossW, S.ShieldC + F * Bd.BossF + R * Bd.BossW, Bd.BossR, PBoss});
		}
		// a sphere round all of it, for a quick first test
		FVector C = S.Pelvis + S.Spine * 30.0f;
		float Rad = 0.0f;
		for (const FCap& Cp : Out.Caps)
		{
			Rad = FMath::Max(Rad, FMath::Max(float(FVector::Dist(C, Cp.A)), float(FVector::Dist(C, Cp.B))) + Cp.R);
		}
		for (const FSlab& Sl : Out.Slabs)
		{
			Rad = FMath::Max(Rad, float(FVector::Dist(C, Sl.C)) + float(Sl.H.Size()));
		}
		Out.Centre = C;
		Out.Radius = Rad;
	}

	/** The nearest contact between one man's shape and another's: the gap (cm, below 0 through), the direction to
	 * move the first away from the second, the parts that meet (a slab is PBoss + 1 + its index, as a part). */
	struct FContact { float Gap = 1e9f; FVector N = FVector::UpVector; FVector At = FVector::ZeroVector; int32 PartA = -1, PartB = -1; };
	constexpr int32 PSlab = 32;
	/** All contacts under Margin between shapes A and B (filter: which part pairs count). */
	template <typename TFilter>
	void Contacts(const FShape& A, const FShape& B, float Margin, TFilter Filter, TArray<FContact, TInlineAllocator<16>>& Out)
	{
		if (FVector::Dist(A.Centre, B.Centre) > A.Radius + B.Radius + Margin)
		{
			return;
		}
		auto Push = [&](float G, const FVector& N, const FVector& At, int32 Pa, int32 Pb)
		{
			if (G < Margin)
			{
				Out.Add({G, N, At, Pa, Pb});
			}
		};
		FVector N, At;
		for (const FCap& Ca : A.Caps)
		{
			for (const FCap& Cb : B.Caps)
			{
				if (!Filter(Ca.Part, Cb.Part))
				{
					continue;
				}
				// a cheap bound first: the segments' middles
				const float Reach = 0.5f * float(FVector::Dist(Ca.A, Ca.B) + FVector::Dist(Cb.A, Cb.B)) + Ca.R + Cb.R + Margin;
				if (FVector::DistSquared(0.5f * (Ca.A + Ca.B), 0.5f * (Cb.A + Cb.B)) > Reach * Reach)
				{
					continue;
				}
				const float G = CapCap(Ca, Cb, N, At);
				Push(G, N, At, Ca.Part, Cb.Part);
			}
			for (int32 j = 0; j < B.Slabs.Num(); ++j)
			{
				if (!Filter(Ca.Part, PSlab + j))
				{
					continue;
				}
				const FSlab& Sb = B.Slabs[j];
				const float Reach = 0.5f * float(FVector::Dist(Ca.A, Ca.B)) + float(Sb.H.Size()) + Ca.R + Margin;
				if (FVector::DistSquared(0.5f * (Ca.A + Ca.B), Sb.C) > Reach * Reach)
				{
					continue;
				}
				const float G = CapSlab(Ca, Sb, N, At);
				Push(G, N, At, Ca.Part, PSlab + j);
			}
		}
		for (int32 i = 0; i < A.Slabs.Num(); ++i)
		{
			const FSlab& Sa = A.Slabs[i];
			for (const FCap& Cb : B.Caps)
			{
				if (!Filter(PSlab + i, Cb.Part))
				{
					continue;
				}
				const float Reach = 0.5f * float(FVector::Dist(Cb.A, Cb.B)) + float(Sa.H.Size()) + Cb.R + Margin;
				if (FVector::DistSquared(0.5f * (Cb.A + Cb.B), Sa.C) > Reach * Reach)
				{
					continue;
				}
				const float G = CapSlab(Cb, Sa, N, At);
				Push(G, -N, At, PSlab + i, Cb.Part);
			}
			for (int32 j = 0; j < B.Slabs.Num(); ++j)
			{
				if (!Filter(PSlab + i, PSlab + j))
				{
					continue;
				}
				const FSlab& Sb = B.Slabs[j];
				if (FVector::Dist(Sa.C, Sb.C) > float(Sa.H.Size() + Sb.H.Size()) + Margin)
				{
					continue;
				}
				// board against board: each one's edges and middle lines against the other's slab
				TArray<FCap, TInlineAllocator<8>> W;
				SlabWires(Sa, W);
				for (const FCap& Wa : W)
				{
					const float G = CapSlab(Wa, Sb, N, At);
					Push(G, N, At, PSlab + i, PSlab + j);
				}
				W.Reset();
				SlabWires(Sb, W);
				for (const FCap& Wb : W)
				{
					const float G = CapSlab(Wb, Sa, N, At);
					Push(G, -N, At, PSlab + i, PSlab + j);
				}
			}
		}
	}
	bool IsShieldPart(int32 P) { return P >= PSlab || P == PBoss; }

	const FCap* PartCap(const FShape& X, int32 Part)
	{
		for (const FCap& C : X.Caps)
		{
			if (C.Part == Part)
			{
				return &C;
			}
		}
		return nullptr;
	}

	/** A mark on a man's body: the point of his skin (the solve's capsule round that part), within the given stretch of
	 * it, nearest From (biased to one side by Bias), its outward normal, and the part. */
	bool BodyMark(AColosseumArena::EAim Aim, const AColosseumArena::FSkel& S, const FShape& X, const FVector& From, FVector& Out, FVector& N, int32& Part)
	{
		using EA = AColosseumArena::EAim;
		float U0 = 0.35f, U1 = 0.7f;
		FVector Bias = FVector::ZeroVector;
		switch (Aim)
		{
		case EA::LeftKnee: Part = PThighL; U0 = 0.65f; U1 = 0.92f; break;
		case EA::Shin: Part = PShinL; U0 = 0.12f; U1 = 0.4f; break;
		case EA::Flank: Part = PTrunk; U0 = 0.25f; U1 = 0.5f; break;     // belly and ribs on the side the blade comes from (his shield beaten off it)
		case EA::Shoulder: Part = PChest; U0 = 0.0f; U1 = 1.0f; break;     // the breast and shoulder on the blade's side, over his guard
		case EA::Face: Part = PHead; U0 = 0.2f; U1 = 0.6f; break;
		default:
		{
			// the thigh nearer the blade
			const FCap* L = PartCap(X, PThighL);
			const FCap* R = PartCap(X, PThighR);
			Part = L && R && FVector::DistSquared(0.5f * (L->A + L->B), From) < FVector::DistSquared(0.5f * (R->A + R->B), From) ? PThighL : PThighR;
			U0 = 0.3f; U1 = 0.65f;
			break;
		}
		}
		const FCap* C = PartCap(X, Part);
		if (!C)
		{
			return false;
		}
		const FVector Ax = C->B - C->A;
		const FVector Toward = From + Bias;
		const float L2 = FMath::Max(float(Ax.SizeSquared()), 1e-3f);
		const float T = FMath::Clamp(float((Toward - C->A) | Ax) / L2, U0, U1);
		const FVector P = C->A + Ax * T;
		FVector Side = Toward - P;
		const FVector AxN = Ax.GetSafeNormal();
		Side -= AxN * (Side | AxN);
		N = Side.GetSafeNormal();
		if (N.IsNearlyZero())
		{
			N = (From - P).GetSafeNormal();
		}
		Out = P + N * C->R;
		return true;
	}

	/** A blade's segment against a man's shield: does it pass through the board? */
	bool ThroughShield(const FShape& X, const FVector& A, const FVector& B, float R)
	{
		const FCap Seg{A, B, R, PWeapon};
		FVector N, At;
		for (const FSlab& Sl : X.Slabs)
		{
			if (CapSlab(Seg, Sl, N, At) < 0.0f)
			{
				return true;
			}
		}
		return false;
	}

	/** Where a blow meant for Toward meets his shield's face: on the line from From, kept inside the rim. */
	bool ShieldMark(const AColosseumArena::FSkel& S, const FVector& From, const FVector& Toward, FVector& Out, FVector& N)
	{
		FBoard Bd;
		if (S.bShieldDropped || !BoardOf(S.Kind, Bd))
		{
			return false;
		}
		const FVector F = S.ShieldF.GetSafeNormal(), U = S.ShieldU.GetSafeNormal(), R = FVector::CrossProduct(U, F).GetSafeNormal();
		const FVector D = Toward - From;
		const float Den = float(D | F);
		FVector P = Toward;
		if (Den < -1e-3f)
		{
			P = From + D * FMath::Clamp(float((S.ShieldC - From) | F) / Den, 0.0f, 1.3f);
		}
		const float Y = FMath::Clamp(float((P - S.ShieldC) | R), -(Bd.W - 7.0f), Bd.W - 7.0f);
		const float Z = FMath::Clamp(float((P - S.ShieldC) | U), -(Bd.H - 7.0f), Bd.H - 7.0f);
		Out = S.ShieldC + R * Y + U * Z + F * (0.5f - Bd.Sag * FMath::Square(Y / Bd.W));
		N = F;
		return true;
	}

	/** The candidates for a mark, most wanted first. */
	TArray<AColosseumArena::EAim, TInlineAllocator<3>> MarksFor(AColosseumArena::EAim Aim)
	{
		using EA = AColosseumArena::EAim;
		switch (Aim)
		{
		case EA::Flank: return {EA::Flank, EA::RightThigh, EA::Shoulder};
		case EA::Shoulder: return {EA::Shoulder, EA::Flank, EA::RightThigh};
		case EA::Face: return {EA::Face, EA::Shoulder, EA::Flank};
		case EA::LeftKnee: return {EA::LeftKnee, EA::RightThigh, EA::Shin};
		case EA::Shin: return {EA::Shin, EA::LeftKnee, EA::RightThigh};
		default: return {EA::RightThigh, EA::Flank, EA::LeftKnee};
		}
	}

	/** The weapon hand(s): the net fighter holds the trident in his left until the net is cast, then in both. */
	int32 WeaponHand(const AColosseumArena::FSkel& S) { return S.Kind == EKind::Retiarius && S.Net < 0.5f ? 0 : 1; }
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
	// going down with him and tipping back over his left side; Joints keeps every part of him above the sand);
	// getting up shield first, or only to a knee (the appeal)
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
			P.L = FVector(-66, 54, 10); P.R = FVector(-20, -48, 26); P.Blade = FVector(0.8, -0.5, -0.3); P.Tilt = -75; };
		FMaker Fa(TEXT("fall"), G);
		Fa.At(0.10f, [](FP& P) { P.Lean = -14; P.R = FVector(20, -55, 118); P.L = FVector(10, 42, 100); P.Head = -10; })
		  .At(0.32f, [](FP& P) { P.Kneel = 1.0f; P.PelvisZ = 50; P.Lunge = -16; P.Lean = -12; P.L = FVector(0, 42, 70); P.R = FVector(15, -50, 88); P.Front = -12; })
		  .At(0.68f, [](FP& P) { P.Kneel = 0.4f; P.PelvisZ = 22; P.Lunge = -40; P.Lean = -30; P.L = FVector(-42, 52, 26); P.Head = 12; P.Tilt = -50; P.Front = -30; P.Rear = -15; })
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
		// (a step in over him: going over backwards, the beaten man's seat lands well behind his own stance)
		Ov.At(0.40f, [](FP& P) { P.Lean += 14; P.PelvisZ -= 4; P.R = FVector(40, -20, 120); P.Blade = FVector(0.6, 0, -0.8); P.Head = 18;
			P.Lunge += 30; P.Front += 30; P.Rear += 30; P.R.X += 30; P.L.X += 30; })
		  .Hold(9.0f).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
		R.Add(Ov.M);
	}
	// the defeats (EDefeat; PLAN.md "Varied gladiator defeats (2026-12-18)"): each a stagger, a fall, a rise and a rise
	// to a knee, at Reacts[DefeatMoves + 4 * type]. The falls are not a sinking on bent knees (the user's note): the
	// body goes over as a stiff pendulum about the heels it stands on, the legs straight, the hips bending only a
	// little, until his seat meets the sand; then the shoulders go down and the head, tucked, last. The topple is
	// integrated here, d2(angle)/dt2 = g / L sin(angle) from the angle and speed the stagger leaves him with, and the
	// keys are laid on it every 50 ms (the moves' Hermite curve passes through them); the arms are placed off the
	// shoulders in the trunk's own frame, as Joints turns it (TipW). The four:
	//   back:   a blow drives him straight back; the front foot comes back a step, then he goes over, arms flung up and
	//           forward, flat on his back.
	//   kick:   (the winner's push kick into his board, Animate) the board is slammed into him and he goes over at once
	//           from his stance, over the rear heel, the front leg lifting with him; stiff, the board held on him.
	//   disarm: his weapon is struck out of his hand (FFigure::FlyAt); he gives ground a step, the heel catches, and he
	//           sits down hard, hips bent, then the shoulders go back.
	//   side:   (the winner's barge, Animate) driven aside two quick steps to his right, then over the right foot onto
	//           his right side, the sword arm going down to the sand.
	for (EKind K : {EKind::Murmillo, EKind::Thraex, EKind::Secutor, EKind::Hoplomachus, EKind::Provocator, EKind::Retiarius})
	{
		const FPose G = GuardOf(K);
		const FStance St = StanceOf(K);
		const bool bRetK = K == EKind::Retiarius;
		const float Slow = IsHeavy(K) ? 1.25f : bRetK ? 0.85f : 1.0f;
		TArray<FMove>& R = Reacts.FindChecked(K);
		check(R.Num() == DefeatMoves);
		TArray<FVector2D>& Kneel = DefeatKneel.FindOrAdd(K);
		Kneel.SetNum(int32(EDefeat::Num));
		const float Lg = St.Long, Wd = St.Wide;
		// (the pelvis to the heel a straight leg stands on; the seat on the sand at 15 cm)
		constexpr float Rad = 84.0f, Seat = 15.0f, Grav = 981.0f, Arm = 100.0f;
		const float Land = FMath::Acos((Seat - 2.0f) / Rad);
		// a trunk's frame, as Joints makes it, in the stance's (x forward, y left, z up)
		auto Axes = [](float Lean, float Side, float LeftFwd, FVector& Sp, FVector& Rs, FVector& Fs)
		{
			const FVector X(1, 0, 0), Rt(0, -1, 0), Z(0, 0, 1);
			const float L = FMath::DegreesToRadians(Lean), S = FMath::DegreesToRadians(Side), T = FMath::DegreesToRadians(-LeftFwd);
			Sp = (Z * FMath::Cos(L) + X * FMath::Sin(L)) * FMath::Cos(S) + Rt * FMath::Sin(S);
			Rs = Rt * FMath::Cos(T) + X * FMath::Sin(T);
			Fs = FVector::CrossProduct(Rs, Z).GetSafeNormal();
			const float Tip = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(Sp | Z), -1.0f, 1.0f)));
			const float W = FMath::SmoothStep(40.0f, 55.0f, Tip);
			if (W > 0.0f)
			{
				const FQuat Q = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(Z, Sp), W);
				Rs = Q.RotateVector(Rs).GetSafeNormal();
				Fs = Q.RotateVector(Fs).GetSafeNormal();
			}
		};
		// the trunk tipped Phi degrees towards Dir (x, y in the stance's frame), as Lean and Side
		auto TipTo = [](const FVector2D& Dir, float Phi, float& Lean, float& Side)
		{
			const float P = FMath::DegreesToRadians(Phi);
			Lean = FMath::RadiansToDegrees(FMath::Atan2(float(Dir.X) * FMath::Sin(P), FMath::Cos(P)));
			Side = FMath::RadiansToDegrees(FMath::Atan2(-float(Dir.Y) * FMath::Sin(P), FMath::Sqrt(FMath::Square(FMath::Cos(P)) + FMath::Square(float(Dir.X) * FMath::Sin(P)))));
		};
		// the hands off the shoulders, in the trunk's frame (A along the spine, B the chest's forward, C to the left),
		// given the pelvis where it is in the stance's frame: as the pose has them (off the stance's middle, moved
		// with Lat)
		auto Hands = [&](FPose& P, const FVector& Pelvis, const FVector& RO, const FVector& LO)
		{
			FVector Sp, Rs, Fs;
			Axes(P.Lean, P.Side, P.LeftFwd, Sp, Rs, Fs);
			const FVector Ch = Pelvis + Sp * 48.0f;
			const FVector Hr = Ch + Rs * 19.0f + Sp * RO.X + Fs * RO.Y - Rs * RO.Z;
			const FVector Hl = Ch - Rs * 19.0f + Sp * LO.X + Fs * LO.Y - Rs * LO.Z;
			P.R = FVector(Hr.X, Hr.Y - P.Lat, FMath::Max(float(Hr.Z), 6.0f));
			P.L = FVector(Hl.X, Hl.Y - P.Lat, FMath::Max(float(Hl.Z), 6.0f));
			if (bRetK)
			{
				// (the trident held across him in both hands: the fore hand along the shaft from the rear one)
				const FVector Hf = Hr + (Fs * 0.55f - Rs * 0.83f) * 55.0f;
				P.L = FVector(Hf.X, Hf.Y - P.Lat, FMath::Max(float(Hf.Z), 6.0f));
			}
		};
		struct FSpec
		{
			FVector2D Dir;       // where he goes over (x forward, y left)
			float Th0, W0;       // the topple's angle (degrees) and speed (rad/s) as the fall begins
			float Curl;          // the hips' bend by the time his seat lands (degrees)
			float Head0, Head1;  // the head bowed: as he goes, and tucked as he lands
			float Front, Rear, Lat;   // where the stagger leaves the feet (the pose's steps, and the stance aside)
			FVector R0, R1, R2, L0, L1, L2;   // the hands off the shoulders: at the start, half way over, lying
			float TiltLie;
			FVector BladeLie;
		};
		FSpec Sp[int32(EDefeat::Num)];
		// (back) the front foot back beside the rear one
		Sp[0] = {FVector2D(-1, 0), 10.0f, 1.1f, 10.0f, 4.0f, 30.0f, -Lg + 12.0f, -2.0f, 0.0f,
			FVector(-30, 25, -12), FVector(8, 42, -22), FVector(6, -4, -50), FVector(-25, 36, 4), FVector(-6, 38, 12), FVector(2, 0, 45), -75.0f, FVector(0.2, -0.98, -0.05)};
		// (kick) from his stance, over the rear heel
		Sp[1] = {FVector2D(-0.97, -0.24), 7.0f, 2.0f, 5.0f, -6.0f, 24.0f, 0.0f, 0.0f, 0.0f,
			FVector(-22, 20, -26), FVector(10, 26, -42), FVector(8, -4, -50), FVector(-26, 18, 2), FVector(-20, 22, 8), FVector(-4, 6, 40), -70.0f, FVector(0.3, -0.95, -0.05)};
		// (disarm) a step back, then over the heel onto his seat
		Sp[2] = {FVector2D(-0.97, 0.24), 12.0f, 0.9f, 34.0f, 14.0f, 34.0f, -Lg + 14.0f, -6.0f, 0.0f,
			FVector(22, -12, -34), FVector(26, 12, -46), FVector(6, -10, -52), FVector(-20, 40, 0), FVector(0, 44, 16), FVector(0, 6, 45), -72.0f, FVector(0.2, -0.98, -0.05)};
		// (side) two quick steps to his right, then over the right foot
		Sp[3] = {FVector2D(-0.30, -0.95), 8.0f, 1.3f, 20.0f, 8.0f, 20.0f, -8.0f, -4.0f, -36.0f,
			FVector(-24, 26, -16), FVector(-34, 18, -34), FVector(-30, 12, -42), FVector(-20, 36, 6), FVector(-10, 38, 10), FVector(0, 36, 8), -55.0f, FVector(0.7, -0.5, -0.5)};
		for (int32 d = 0; d < int32(EDefeat::Num); ++d)
		{
			const FSpec& Q = Sp[d];
			const FVector2D Dir = Q.Dir.GetSafeNormal();
			// the heel he goes over: back, the rear (or both feet, side by side); aside, the right foot's outer edge
			const float RearBall = -0.5f * Lg + Q.Rear, FrontBall = 0.5f * Lg + Q.Front;
			FVector2D Pivot;
			if (d == int32(EDefeat::Side))
			{
				Pivot = FVector2D(0.5f * (RearBall + FrontBall) - 8.0f, Q.Lat - 0.5f * Wd - 5.0f);
			}
			else if (d == int32(EDefeat::Kick))
			{
				Pivot = FVector2D(RearBall - 13.0f, -0.5f * Wd - 4.0f);
			}
			else
			{
				Pivot = FVector2D(0.5f * (RearBall + FrontBall) - 14.0f, 0.0f);
			}
			auto PelvisAt = [&](float Th) { const float A = FMath::DegreesToRadians(Th); return FVector(Pivot + Dir * (Rad * FMath::Sin(A)), 2.0f + Rad * FMath::Cos(A)); };
			// the stagger: to the topple's start in the half second before the fall (FallIn)
			const FVector P0 = PelvisAt(Q.Th0);
			FMaker Sg(TEXT("defeat stagger"), G);
			auto Stagger = [&](float T, float U, float Lean, float Head, float Th, const FVector& RO, const FVector& LO, float Tilt, float Toe)
			{
				Sg.At(T, [&](FP& P)
				{
					P.Front = Q.Front * Smooth(U); P.Rear = Q.Rear * Smooth(U); P.Lat = Q.Lat * Smooth(U);
					const FVector Pv = FMath::Lerp(FVector(0, 0, G.PelvisZ), PelvisAt(Th), Smooth(U));
					P.Lunge = Pv.X; P.Aside = Pv.Y - P.Lat; P.PelvisZ = Pv.Z + 2.0f;
					P.Lean = Lean; P.Side = 0.0f; P.Head = Head; P.LeftFwd = FMath::Lerp(G.LeftFwd, 15.0f, U);
					if (d == int32(EDefeat::Side)) { P.Lean = G.Lean * (1.0f - U); P.Side = 14.0f * U; }
					Hands(P, FVector(Pv.X, Pv.Y, Pv.Z), RO, LO);
					P.Tilt = Tilt; P.Toe = Toe; P.Kneel = 0.0f;
				});
			};
			FVector RG, LG;
			{
				// (the guard's hands off his shoulders, for the stagger's start)
				FVector A, Rs, Fs;
				Axes(G.Lean, 0.0f, G.LeftFwd, A, Rs, Fs);
				const FVector Ch = FVector(0, 0, G.PelvisZ) + A * 48.0f;
				auto Off = [&](const FVector& H, float s) { const FVector D = H - (Ch + Rs * (19.0f * s)); return FVector(D | A, D | Fs, -(D | Rs)); };
				RG = Off(G.R, 1.0f);
				LG = Off(G.L, -1.0f);
			}
			if (d == int32(EDefeat::Kick))
			{
				// cut, braced again, then the board driven into him at 0.40 s and the body already going
				Stagger(0.12f, 0.03f, G.Lean - 14.0f, -10.0f, 0.0f, FMath::Lerp(RG, Q.R0, 0.6f), LG, -10.0f, 0.0f);
				Stagger(0.39f, 0.06f, G.Lean - 6.0f, -4.0f, 0.0f, FMath::Lerp(RG, Q.R0, 0.8f), LG, 0.0f, 0.0f);
				Stagger(0.45f, 0.42f, -2.0f, -12.0f, 2.0f, Q.R0, Q.L0, -12.0f, 2.0f);
				Stagger(0.50f, 1.0f, -Q.Th0 - 4.0f, Q.Head0, Q.Th0, Q.R0, Q.L0, -Q.Th0 - 6.0f, Q.Th0);
			}
			else if (d == int32(EDefeat::Side))
			{
				// the thrust landing, then the barge at 0.30 s: the board shoved across him, two steps to his right
				Stagger(0.12f, 0.08f, G.Lean - 10.0f, -8.0f, 0.0f, FMath::Lerp(RG, Q.R0, 0.5f), LG, -8.0f, 0.0f);
				Stagger(0.32f, 0.35f, G.Lean - 4.0f, -6.0f, 2.0f, Q.R0, FMath::Lerp(LG, Q.L0, 0.6f) + FVector(0, -8, -10), -12.0f, 0.0f);
				Stagger(0.50f, 1.0f, G.Lean * 0.2f, Q.Head0, Q.Th0, Q.R0, Q.L0, -20.0f, 0.0f);
			}
			else
			{
				// the blow (or the weapon struck away, the arm flung back), the step back, the body going over
				Stagger(0.12f, 0.15f, G.Lean - 16.0f, -12.0f, 1.0f, FMath::Lerp(RG, Q.R0, 0.7f), FMath::Lerp(LG, Q.L0, 0.5f), -16.0f, 0.0f);
				Stagger(0.34f, 0.70f, -6.0f, -4.0f, Q.Th0 * 0.5f, Q.R0, Q.L0, -10.0f, 6.0f);
				Stagger(0.50f, 1.0f, -Q.Th0 - 4.0f, Q.Head0, Q.Th0, Q.R0, Q.L0, -Q.Th0 - 6.0f, Q.Th0);
			}
			Sg.Hold(0.70f).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
			R.Add(Sg.M);
			// the fall: the pendulum from the stagger's end
			FMaker Fa(TEXT("defeat fall"), Sg.P);
			Fa.M.Keys.Reset();
			float Th = FMath::DegreesToRadians(Q.Th0), W = Q.W0, T = 0.0f, NextKey = 0.0f;
			const float Th0 = Th;
			FVector PLie = PelvisAt(FMath::RadiansToDegrees(Land));
			float TLand = 0.95f;
			auto Pose = [&](float ThDeg, float Phi, float Head, float Qf, FP& P)
			{
				const FVector Pv = ThDeg >= FMath::RadiansToDegrees(Land) - 0.01f ? PLie : PelvisAt(ThDeg);
				P.Front = Q.Front; P.Rear = Q.Rear; P.Lat = Q.Lat;
				P.Lunge = Pv.X; P.Aside = Pv.Y - Q.Lat; P.PelvisZ = Pv.Z + 2.0f;
				TipTo(Dir, Phi, P.Lean, P.Side);
				P.Head = Head; P.LeftFwd = FMath::Lerp(15.0f, 8.0f, Qf); P.Kneel = 0.0f;
				const FVector RO = Qf < 0.5f ? FMath::Lerp(Q.R0, Q.R1, Smooth(Qf / 0.5f)) : FMath::Lerp(Q.R1, Q.R2, Smooth((Qf - 0.5f) / 0.5f));
				const FVector LO = Qf < 0.5f ? FMath::Lerp(Q.L0, Q.L1, Smooth(Qf / 0.5f)) : FMath::Lerp(Q.L1, Q.L2, Smooth((Qf - 0.5f) / 0.5f));
				Hands(P, Pv, RO, LO);
				P.Tilt = FMath::Lerp(Sg.P.Tilt, Q.TiltLie, Smooth(Qf));
				P.Blade = FMath::Lerp(Sg.P.Blade, Q.BladeLie, Smooth(Qf)).GetSafeNormal();
				P.Toe = d == int32(EDefeat::Side) ? 8.0f * Qf : FMath::Min(FMath::RadiansToDegrees(float(ThDeg)), 70.0f);
			};
			while (Th < Land && T < 0.9f)
			{
				if (T >= NextKey - 1e-4f)
				{
					const float Deg = FMath::RadiansToDegrees(Th);
					const float Qf = (Th - Th0) / (Land - Th0);
					const float Phi = Deg + 4.0f - Q.Curl * Smooth(Qf);
					const float Head = FMath::Lerp(Q.Head0, Q.Head1, Smooth(Qf));
					Fa.At(T, [&](FP& P) { Pose(Deg, Phi, Head, Qf, P); });
					NextKey += 0.05f;
				}
				W += Grav / Arm * FMath::Sin(Th) * 0.001f;
				Th += W * 0.001f;
				T += 0.001f;
			}
			TLand = T;
			const float LandDeg = FMath::RadiansToDegrees(Land);
			const float PhiLand = LandDeg + 4.0f - Q.Curl;
			const float PhiLie = d == int32(EDefeat::Side) ? 80.0f : 86.0f;
			// the seat on the sand; the shoulders follow it down, the head last, with a small bounce
			Fa.At(TLand, [&](FP& P) { Pose(LandDeg, PhiLand, Q.Head1, 1.0f, P); });
			Fa.At(TLand + 0.08f, [&](FP& P) { Pose(LandDeg, FMath::Lerp(PhiLand, PhiLie, 0.6f), Q.Head1 - 14.0f, 1.0f, P); });
			Fa.At(TLand + 0.20f, [&](FP& P) { Pose(LandDeg, PhiLie + 1.5f, Q.Head1 - 6.0f, 1.0f, P); });
			Fa.At(FMath::Max(TLand + 0.36f, 0.95f), [&](FP& P) { Pose(LandDeg, PhiLie, Q.Head1, 1.0f, P); P.Toe = d == int32(EDefeat::Side) ? 8.0f : 60.0f; });
			const FPose Lie = Fa.P;
			Fa.Hold(8.0f).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
			R.Add(Fa.M);
			UE_LOG(LogTemp, Display, TEXT("Colosseum: defeat %d of kind %d: the seat lands %.2f s into the fall, %.0f cm behind and %.0f aside of his stance"),
				d, int32(K), TLand, -PLie.X, PLie.Y);
			// getting up where he lies, then back to his place (the rise) or kneeling there for the appeal
			const float XL = PLie.X, YL = PLie.Y;
			const bool bSideLie = d == int32(EDefeat::Side);
			const FVector2D KneelAt = bSideLie ? FVector2D(XL + 18.0f, YL + 38.0f) : FVector2D(XL + 38.0f, YL);
			Kneel[d] = KneelAt;
			auto Shifted = [](FPose P, const FVector2D& At)
			{
				P.Lunge += At.X; P.Front += At.X; P.Rear += At.X; P.R.X += At.X; P.L.X += At.X; P.Lat = At.Y; P.Aside = 0.0f;
				return P;
			};
			auto Up1 = [&](FP& P)
			{
				// sitting up (from the back), or up on the right elbow (from the side); the feet drawn in
				P = Lie;
				const FVector Pv(XL + (bSideLie ? 4.0f : 8.0f), YL + (bSideLie ? 8.0f : 0.0f), Seat);
				P.Lunge = Pv.X; P.Aside = Pv.Y - P.Lat; P.PelvisZ = Seat + 2.0f;
				TipTo(Dir, bSideLie ? 52.0f : 42.0f, P.Lean, P.Side);
				P.Head = 10.0f; P.Toe = 0.0f;
				// (the feet drawn in towards him, the knees up: ahead of his seat on his back, ahead and towards it on his side)
				const FVector2D Ft = bSideLie ? FVector2D(XL + 34.0f, YL + 34.0f) : FVector2D(XL + 50.0f, YL);
				P.Front = Ft.X + 2.0f - 0.5f * Lg; P.Rear = Ft.X - 2.0f + 0.5f * Lg; P.Lat = Ft.Y; P.Aside = Pv.Y - P.Lat;
				Hands(P, Pv, bSideLie ? FVector(-38, 8, -22) : FVector(-30, -22, -30), bSideLie ? FVector(-15, 38, 12) : FVector(-26, 12, 34));
				P.Tilt = bSideLie ? -40.0f : -45.0f;
			};
			auto Up2 = [&](FP& P)
			{
				// over onto the right knee, the left hand (or the board's rim) on the sand ahead
				const FVector2D At(KneelAt.X - 8.0f, KneelAt.Y);
				P = Shifted(G, At);
				P.Kneel = 1.0f; P.PelvisZ = 40.0f; P.Lean = 30.0f; P.Side = 0.0f; P.Head = 4.0f; P.Toe = 0.0f; P.LeftFwd = 20.0f;
				P.L = FVector(At.X + 40.0f, 26.0f, 16.0f); P.R = FVector(At.X + 22.0f, -34.0f, 30.0f);
				P.Front = At.X - 10.0f; P.Rear = At.X - 5.0f; P.Tilt = 0.0f;
				if (d == int32(EDefeat::Disarm))
				{
					// (his sword struck away lies ahead of his right knee: bent low over it, the right hand down to its grip,
					// LaunchWeapon)
					// (bent low enough that the arm reaches the grip on the sand: at 66 degrees and 34 cm the shoulder stood
					// 63 cm over it, past the arm's 55, and the fist stopped 15-18 cm short of it)
					P.Lean = 76.0f; P.PelvisZ = 30.0f; P.Head = 24.0f;
					P.R = FVector(At.X + DisarmRestOff.X, DisarmRestOff.Y, 6.0f);
				}
			};
			FMaker Ri(TEXT("defeat rise"), G);
			Ri.M.Keys.Reset();
			Ri.P = Lie; Ri.Hold(0.0f);
			Ri.At(0.50f * Slow, Up1)
			  .At(0.95f * Slow, Up2)
			  .At(1.30f * Slow, [&](FP& P) { FPose K1 = G; K1.Kneel = 1.0f; K1.PelvisZ = 52; K1.Lunge = -10; K1.Lean = 16; K1.L = FVector(34, 12, 72); K1.R = FVector(10, -30, 80);
				K1.Blade = FVector(0.9, 0, -0.3); K1.Front = -5; K1.Rear = -10; P = Shifted(K1, KneelAt); })
			  .At(2.10f * Slow, [&](FP& P) { FPose S1 = G; S1.PelvisZ = G.PelvisZ + 6; S1.Lean = G.Lean - 4; P = Shifted(S1, FVector2D(KneelAt.X * 0.55f, KneelAt.Y * 0.55f)); })
			  .Back(2.60f * Slow).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
			R.Add(Ri.M);
			FMaker Kn(TEXT("defeat rise to a knee"), G);
			Kn.M.Keys.Reset();
			Kn.P = Lie; Kn.Hold(0.0f);
			Kn.At(0.50f * Slow, Up1)
			  .At(0.95f * Slow, Up2)
			  .At(1.30f * Slow, [&](FP& P) { FPose K1 = G; K1.Kneel = 1.0f; K1.PelvisZ = 52; K1.Lunge = 0; K1.Lean = 6; K1.L = FVector(14, 22, 100); K1.R = FVector(30, -28, 45);
				K1.Blade = FVector(0.3, 0, -1); K1.Front = 10; K1.Rear = -25; K1.Tilt = 0; P = Shifted(K1, KneelAt); })
			  .Hold(9.0f).Info(0.0f, 0, 1, 0.0f, 0.0f, 0.0f, false);
			R.Add(Kn.M);
		}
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

	// The blows' marks (AimBlow): where each lands when it gets through, and from when in the move the hand is steered
	// to it. A blow that is read stops on the shield instead. Contact (a shield blow, a shove) pushes and staggers but
	// no longer puts a man down, and the trip and the throw from the clinch are left out: a man goes down only from a
	// wound that is seen to land.
	using EA = EAim;
	struct FMark { const TCHAR* Name; EKind Kind; EA Aim; };
	const FMark Marks[] = {
		{TEXT("thrust"), EKind::Murmillo, EA::Flank}, {TEXT("thrust"), EKind::Secutor, EA::Flank}, {TEXT("thrust"), EKind::Provocator, EA::Flank},
		{TEXT("over the rim"), EKind::Murmillo, EA::Shoulder}, {TEXT("over the rim"), EKind::Secutor, EA::Shoulder}, {TEXT("over the rim"), EKind::Provocator, EA::Shoulder},
		{TEXT("cross thrust"), EKind::Provocator, EA::Flank}, {TEXT("low thrust"), EKind::Provocator, EA::RightThigh},
		{TEXT("hook"), EKind::Thraex, EA::LeftKnee}, {TEXT("rising thrust"), EKind::Thraex, EA::RightThigh}, {TEXT("draw cut"), EKind::Thraex, EA::Shoulder},
		{TEXT("double step"), EKind::Thraex, EA::LeftKnee},
		{TEXT("low thrust"), EKind::Hoplomachus, EA::RightThigh}, {TEXT("high thrust"), EKind::Hoplomachus, EA::Shoulder},
		{TEXT("feint high, low"), EKind::Hoplomachus, EA::RightThigh}, {TEXT("stop thrust"), EKind::Hoplomachus, EA::Shoulder},
		{TEXT("high jab"), EKind::Retiarius, EA::Shoulder}, {TEXT("low jab"), EKind::Retiarius, EA::RightThigh}, {TEXT("jabs"), EKind::Retiarius, EA::Shield},
	};
	for (TPair<EKind, TArray<FMove>>& Kv : Attacks)
	{
		for (FMove& M : Kv.Value)
		{
			if (M.Contact)
			{
				M.Hit = 0.0f;
				if (M.Name == TEXT("trip") || M.Name == TEXT("clinch throw"))
				{
					M.Weight = 0.0f;
				}
				continue;
			}
			for (const FMark& Mk : Marks)
			{
				if (Mk.Kind == Kv.Key && M.Name == Mk.Name)
				{
					M.Aim = uint8(Mk.Aim);
					M.AimFrom = 0.45f * M.Impact;
					if (Mk.Aim == EA::Shield)
					{
						M.Hit = 0.0f;
					}
				}
			}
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
		B.Far = float(FVector2D::Distance(B.Home, B.Mid));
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
	// The fighters are living men by default: solid, lit, in skin and their kit's own materials, no mist
	// (AGhostGladiator::SetLook). -ColosseumGhostFighters: the mist ghosts as they were, for comparison.
	const bool bGhost = FParse::Param(FCommandLine::Get(), TEXT("ColosseumGhostFighters"));
	USkeletalMesh* Mesh = LoadObject<USkeletalMesh>(nullptr, bGhost ? TEXT("/Game/Runtime/Gladiators/Gladiator_FullBody.Gladiator_FullBody")
	                                                                : TEXT("/Game/Runtime/Gladiators/SK_Gladiator.SK_Gladiator"));
	UMaterialInterface* Skin = bGhost ? LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/Gladiators/M_GhostSkin.M_GhostSkin")) : nullptr;
	if (!Mesh || (bGhost && !Skin))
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
		if (!bGhost)
		{
			G->SetLook(Figures[i].Kind, i);
			G->SetShown(bShown);
			SetMist(i, false);
			Bodies.Add(G);
			continue;
		}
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

void AColosseumArena::ResetFights()
{
	// Everything the fights carry from one moment to the next, back to how BeginPlay left it: the arena ticks while
	// the levels load (10.6 to 11 s, never the same twice), and the pairs walk to their places and fight in that time,
	// drawing on their bouts' random streams and moving their timers, wounds, nets and balance. From here on the
	// course depends on nothing but the ticks that follow, so the film is the same on every run.
	Clock = 0.0f;
	for (FFigure& F : Figures)
	{
		FFigure Fresh;
		Fresh.Kind = F.Kind;
		Fresh.Bout = F.Bout;
		Fresh.Quad = F.Quad;
		Fresh.Mist = F.Mist;
		Fresh.Pos = Fresh.Goal = F.Pos;
		Fresh.Yaw = Fresh.GoalYaw = F.Yaw;
		Fresh.Seed = F.Seed;
		Fresh.Stance = StanceOf(F.Kind);
		Fresh.Base = GuardOf(F.Kind);
		const FPose& G = Fresh.Base;
		Fresh.PelvisZ.Set(G.PelvisZ); Fresh.Lunge.Set(G.Lunge); Fresh.Front.Set(G.Front); Fresh.Rear.Set(G.Rear); Fresh.Lean.Set(G.Lean);
		Fresh.LeftFwd.Set(G.LeftFwd); Fresh.Head.Set(G.Head); Fresh.Kneel.Set(G.Kneel); Fresh.Tilt.Set(G.Tilt); Fresh.Net.Set(G.Net);
		Fresh.R.Set(G.R); Fresh.L.Set(G.L); Fresh.Blade.Set(G.Blade);
		Fresh.Shown = G;
		Fresh.Body = F.Pos;
		F = Fresh;
	}
	for (int32 b = 0; b < Bouts.Num(); ++b)
	{
		FBout& B = Bouts[b];
		FBout Fresh;
		Fresh.A = B.A;
		Fresh.B = B.B;
		Fresh.Home = Fresh.MidGoal = B.Home;
		Fresh.Range = B.Range;
		Fresh.Rand.Initialize(130 + 17 * b);
		Fresh.PhaseLength = Fresh.Rand.FRandRange(2.0f, 4.0f);
		Fresh.SinceRest = Fresh.Rand.FRandRange(0.0f, 40.0f);
		Fresh.OrbitRate = (b % 2 ? -1.0f : 1.0f) * Fresh.Rand.FRandRange(0.15f, 0.3f);
		B = Fresh;
		B.Mid = 0.5f * (Figures[B.A].Pos + Figures[B.B].Pos);
		B.Gap = B.GapGoal = FVector2D::Distance(Figures[B.A].Pos, Figures[B.B].Pos);
		B.Far = float(FVector2D::Distance(B.Home, B.Mid));
	}
	for (AGhostGladiator* G : Bodies)
	{
		if (G)
		{
			G->ResetMotion();
		}
	}
}

void AColosseumArena::HoldSalute(bool bInstant)
{
	if (bInstant && !Figures.IsEmpty() && !Bouts.IsEmpty())
	{
		ResetFights();
	}
	bSaluting = true;
	bSaluteRaised = false;
	LowerAt = -1.0f;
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
			F.YawVel = 0.0f;
			F.bFeetKnown = false;
			F.bStride = false;
			F.Travel = 0.0f;
			F.Carry.Set(0.0f);
			F.Salute.Set(0.25f);        // already at attention, so the feet are set down side by side
		}
	}
}

void AColosseumArena::StartProgramme(bool bHeld)
{
	float Minutes = FightLength / 60.0f;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumFightMinutes="), Minutes);
	FightLength = FMath::Max(0.5f, Minutes) * 60.0f;
	// they begin in the line (BeginPlay puts them there), at attention
	HoldSalute(true);
	Programme = bHeld ? EProgramme::Off : EProgramme::ToLine;
	bHoldProgramme = bHeld;
	ProgrammeTime = 0.0f;
}

void AColosseumArena::HoldProgramme()
{
	bHoldProgramme = true;
}

void AColosseumArena::ResumeProgramme(bool bGreeting)
{
	bHoldProgramme = false;
	if (Programme == EProgramme::Off && !Bouts.IsEmpty())
	{
		if (!bGreeting)
		{
			StartBout();
		}
		Programme = bGreeting ? EProgramme::ToLine : EProgramme::Fights;
		ProgrammeTime = 0.0f;
		UE_LOG(LogTemp, Display, TEXT("Colosseum: games at %.1f s: %s"), Clock, bGreeting ? TEXT("to the line") : TEXT("fights"));
	}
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
		static const TCHAR* Names[] = {TEXT("held"), TEXT("to the line"), TEXT("greeting"), TEXT("salute"), TEXT("fights"), TEXT("end of the fights")};
		UE_LOG(LogTemp, Display, TEXT("Colosseum: games at %.1f s: %s"), Clock, Names[uint8(P)]);
		Programme = P;
		ProgrammeTime = 0.0f;
	};
	switch (Programme)
	{
	case EProgramme::ToLine:
	{
		// a walk back to the line: on to the greeting once all eight stand in their places (or after a minute):
		// there, done with their stride, facing the box, and both feet down for half a second
		bool bAll = true;
		for (int32 Slot = 0; Slot < 4; ++Slot)
		{
			const FBout& B = Bouts[LineOrder[Slot]];
			for (int32 s = 0; s < 2; ++s)
			{
				const FFigure& F = Figures[s == 0 ? B.A : B.B];
				bAll &= FVector2D::Distance(F.Pos, LinePlace(Slot, s)) < 40.0f;
				bAll &= bOldFeet || (!F.bStride && F.Quiet > 0.5f && FMath::Abs(FMath::FindDeltaAngleDegrees(F.Yaw, YawTo(F.Pos, ImperialBox))) < 15.0f);
			}
		}
		if (bHoldProgramme)
		{
			Next(EProgramme::Off);   // they walk on to the line and wait there
		}
		else if (bAll || ProgrammeTime > 60.0f)
		{
			Next(EProgramme::Greeting);
		}
		break;
	}
	case EProgramme::Greeting:
		// a moment facing the box, then the weapons go up and the emperor raises his hand
		if (bHoldProgramme)
		{
			HoldSalute(false);
			Next(EProgramme::Off);
		}
		else if (ProgrammeTime > 3.0f)
		{
			SetSaluteRaised(true);
			AColosseumFigure::SaluteAll(GetWorld());
			Next(EProgramme::Saluted);
		}
		break;
	case EProgramme::Saluted:
		if (bHoldProgramme)
		{
			HoldSalute(false);
			Next(EProgramme::Off);
		}
		else if (ProgrammeTime > 2.0f)
		{
			// the call: the weapons come down when the shout is over, and the pairs go half a second after (StartBout)
			StartBout();
			Next(EProgramme::Fights);
		}
		break;
	case EProgramme::Fights:
		if (bHoldProgramme || ProgrammeTime > FightLength)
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
			Next(bHoldProgramme ? EProgramme::Off : EProgramme::ToLine);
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
		// (the crowd is quiet for the shout and answers it at its end: Tick, AColosseumSound)
		HushCrowd();
		RaisedAt = Clock;
		LowerAt = VoicesEnd = -1.0f;
		bPumped = false;
		Beats.Reset();
		BeatsPerPair = 0;
	}
	bSaluteRaised = bRaised;
}

void AColosseumArena::SaluteVoices(float Delay, float Length, const TArray<float>& Words, int32 WordsPerPair)
{
	if (bSaluteRaised)
	{
		const float Start = Clock + FMath::Max(Delay, 0.0f);
		VoicesEnd = Start + Length;
		Beats.Reset();
		BeatsPerPair = WordsPerPair > 0 && Words.Num() % WordsPerPair == 0 ? WordsPerPair : 0;
		for (float W : Words)
		{
			Beats.Add(Start + W);
		}
	}
}

float AColosseumArena::PumpOf(const FFigure& F) const
{
	// a thrust of the weapon up and forward, on each of his pair's words of the shout (without one: a single thrust
	// a second after the raise): at its height in 0.1 s, back in 0.3. Each man his own way: up to 0.12 s off the
	// word, each thrust 0.6 to 1.3 of the size, about one in six skipped, and a quarter of the men add a small one
	// between the first two words
	auto Pulse = [this](float At)
	{
		const float U = (Clock - At) / 0.4f;
		return U < 0.0f || U > 1.0f ? 0.0f : U < 0.25f ? Smooth(U / 0.25f) : 1.0f - Smooth((U - 0.25f) / 0.75f);
	};
	auto Own = [&F](int32 i, float K) { return Hash01(F.Seed * K + 3.7f * float(i)); };
	if (BeatsPerPair == 0)
	{
		return Pulse(RaisedAt + 1.0f + 0.12f * Own(0, 23.0f)) * FMath::Lerp(0.6f, 1.3f, Own(0, 29.0f));
	}
	const int32 First = (F.Bout * BeatsPerPair) % Beats.Num();
	float P = 0.0f;
	for (int32 i = 0; i < BeatsPerPair; ++i)
	{
		if (Own(i, 31.0f) > 0.16f)
		{
			P = FMath::Max(P, Pulse(Beats[First + i] + 0.12f * Own(i, 23.0f)) * FMath::Lerp(0.6f, 1.3f, Own(i, 29.0f)));
		}
	}
	if (BeatsPerPair > 1 && Own(9, 37.0f) < 0.25f)
	{
		P = FMath::Max(P, 0.4f * Pulse(FMath::Lerp(Beats[First], Beats[First + 1], 0.5f)));
	}
	return P;
}

bool AColosseumArena::SaluteUp(const FFigure& F) const
{
	// his weapon up: from the cue, 0 to 0.18 s late; after the call down, until 0 to 0.2 s after it
	if (bSaluteRaised)
	{
		return Clock - RaisedAt >= 0.18f * Hash01(F.Seed * 17.0f);
	}
	return LoweredAt >= 0.0f && RaisedAt >= 0.0f && LoweredAt > RaisedAt && Clock - LoweredAt < 0.2f * Hash01(F.Seed * 29.0f);
}

void AColosseumArena::HushCrowd()
{
	bHush = true;
	HushAt = Clock;
}

float AColosseumArena::RoarTime() const
{
	// the crowd roars back as the shout ends (without a shout: just after the one thrust)
	return VoicesEnd > 0.0f ? VoicesEnd - 0.05f : RaisedAt + 1.4f;
}

void AColosseumArena::StepSalute(FFigure& F, float Dt) const
{
	FEase& E = F.Salute;
	if (E.Target > 0.99f && E.Value > 0.2f)
	{
		// the raise: a spring under critical damping, each man his own: up in 0.22 to 0.4 s (2.4 / W), going 5 to 25
		// per cent past (the damping 0.4 to 0.7) and settling back within a second
		const float W = FMath::Lerp(11.0f, 6.0f, Hash01(F.Seed * 61.0f)), Z = FMath::Lerp(0.4f, 0.7f, Hash01(F.Seed * 67.0f));
		const int32 N = FMath::Max(1, FMath::CeilToInt(Dt / (1.0f / 240.0f)));
		const float H = Dt / float(N);
		for (int32 i = 0; i < N; ++i)
		{
			E.Velocity += (W * W * (E.Target - E.Value) - 2.0f * Z * W * E.Velocity) * H;
			E.Value += E.Velocity * H;
		}
	}
	else if (E.Target > 0.2f && E.Value > E.Target)
	{
		// lowered to attention, crisply (about 0.3 s, a little quicker or slower by the man), and not past it
		E.Step(Dt, FMath::Lerp(0.1f, 0.14f, Hash01(F.Seed * 71.0f)));
		E.Value = FMath::Max(E.Value, E.Target);
		E.Velocity = E.Value > E.Target ? E.Velocity : 0.0f;
	}
	else
	{
		// to attention from the walk to the line, or out of it as he turns to go
		E.Step(Dt, E.Target > E.Value ? 0.35f : 0.2f);
	}
}

void AColosseumArena::StartBout()
{
	bSaluting = false;
	// the weapons come down (Tick: once the shout is over), then half a second at attention before anyone moves
	LowerAt = Clock;
	const float Beat = bSaluteRaised ? 0.5f : 0.0f;
	for (FBout& B : Bouts)
	{
		B.Beat = Beat;
		B.AtEase = 0.0f;
		B.bGone = false;
		const FFigure& FA = Figures[B.A];
		const FFigure& FB = Figures[B.B];
		B.Mid = 0.5f * (FA.Pos + FB.Pos);
		B.Gap = B.GapGoal = FVector2D::Distance(FA.Pos, FB.Pos);
		B.Orbit = FMath::Atan2(FB.Pos.Y - FA.Pos.Y, FB.Pos.X - FA.Pos.X);
		B.Phase = EPhase::Approach;
		B.PhaseTime = 0.0f;
		// a light jog to their place: 2.6 m/s for the pair that have a few metres to go, 3.2 m/s for those who
		// cross the arena (25 m or so in nine to ten seconds)
		B.Far = float(FVector2D::Distance(B.Home, B.Mid));
		B.ApproachSpeed = FMath::Clamp(B.Far / 6.5f, 260.0f, 320.0f);
		B.Pace = 0.0f;
		B.Arc = -1.0f;
	}
	// the pairs do not all turn in the same instant, and the two whose ways cross just off the line (the pair going
	// north across the arena, and the pair going east) are kept a second apart there
	static const float Departs[4] = {0.15f, 0.3f, 0.75f, 0.0f};
	for (int32 b = 0; b < Bouts.Num(); ++b)
	{
		Bouts[b].Depart = Departs[b % 4];
	}
}

void AColosseumArena::ForceHit(int32 Bout)
{
	FBout& B = Bouts[FMath::Clamp(Bout, 0, Bouts.Num() - 1)];
	B.bForceHit = true;
	B.IntentFor = nullptr;
	if (B.Phase == EPhase::Circle || B.Phase == EPhase::Break || B.Phase == EPhase::Rest)
	{
		Figures[B.A].Rest.Target = Figures[B.B].Rest.Target = 0.0f;
		StartAttack(B);
	}
	else if (B.Phase == EPhase::Close && !bOldFeet)
	{
		// still closing in: the blow he was about to make gives way to the cue's (nothing of it has been seen yet)
		StartAttack(B);
	}
	else if (B.Phase == EPhase::Attack && B.bWillHit && (!B.bLanded || B.Judge >= 0.0f) && !bOldFeet)
	{
		// a blow already on its way to land, its meeting not yet judged: it is the cue's (it fells him)
		B.bDecisive = true;
	}
	// in the middle of a blow, a fall or an appeal: the cue's blow is the next one (StartAttack, or the chain in Attack)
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
		// a blow that must land (the film's cue) comes high, over his guard, where it is seen, when he has one
		bool bHigh = false;
		for (int32 i = 0; i < List.Num(); ++i)
		{
			bHigh |= bMustStrike && (!bRetiarius || i > 0) && List[i].Weight > 0.0f && List[i].Hit > 0.0f && List[i].Aim == uint8(AColosseumArena::EAim::Shoulder);
		}
		auto Allowed = [&](int32 i)
		{
			return (!bRetiarius || i > 0) && List[i].Weight > 0.0f && (!bMustStrike || List[i].Hit > 0.0f) && (!bHigh || List[i].Aim == uint8(AColosseumArena::EAim::Shoulder));
		};
		float Sum = 0.0f;
		for (int32 i = 0; i < List.Num(); ++i)
		{
			Sum += Allowed(i) ? List[i].Weight : 0.0f;
		}
		float R = Rand.FRand() * Sum;
		int32 Last = List.Num() - 1;
		for (int32 i = 0; i < List.Num(); ++i)
		{
			if (Allowed(i))
			{
				Last = i;
				if ((R -= List[i].Weight) <= 0.0f)
				{
					return &List[i];
				}
			}
		}
		return &List[Last];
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
	if (B.bForceHit && !bOldFeet)
	{
		// the film's cue: the net fighter strikes it with the trident from out of the sword's reach (his opponent's
		// tall scutum leaves the secutor's sword little to land on); otherwise as drawn
		B.Attacker = FA.Kind == EKind::Retiarius ? 0 : FB.Kind == EKind::Retiarius ? 1 : B.Attacker;
		// (a pair's second fall in the film goes the other way: the man brought down last time strikes it)
		B.Attacker = B.LastDown >= 0 && FA.Kind != EKind::Retiarius && FB.Kind != EKind::Retiarius ? B.LastDown : B.Attacker;
	}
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
		if (M.Contact == 1 && !bDown)
		{
			// a shield blow takes him on his own shield: the board knocked back with it
			Def.JoltDir = FVector(Dir, 0.0);
			Def.Jolt.Target = FMath::Clamp(Speed / 25.0f, 3.0f, 7.0f);
		}
		Shove(Def, Dir, bDown ? FMath::Max(Speed, 240.0f) : Speed, bDown);
		UE_LOG(LogTemp, Display, TEXT("Colosseum: %s lands, %.0f cm/s%s%s"), *M.Name, bDown ? FMath::Max(Speed, 240.0f) : Speed, bBraced ? TEXT(", braced") : TEXT(""), bDown ? TEXT(", down") : TEXT(""));
		// and the man who shoves is checked a little by it
		Att.BodyVel -= Dir * (0.15f * Speed);
		if (bDown)
		{
			// (a knockdown goes down as a defeat does, half a second after the shove; a kick or a barge is not added to
			// the move that did it)
			EDefeat D = ChooseDefeat(B, Att, Def);
			D = D == EDefeat::Kick ? EDefeat::Back : D;
			++B.Downs;
			B.LastDown = &Def == &Figures[B.A] ? 0 : 1;
			BeginDefeat(Att, Def, D, false);
			Def.FallIn = 0.5f;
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
	if (M.Aim && !bOldFeet)
	{
		// a blow with a mark: judged a moment after Impact by what the blade has met (DirectBout, SolveContact)
		// (a blow that is to land is watched a little longer, and judged the moment its point is on the mark)
		B.Judge = B.bWillHit ? 0.25f : 0.12f;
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

void AColosseumArena::Wound(FBout& B, FFigure& Att, FFigure& Def, bool bDecisive)
{
	// a blade on its mark: he flinches from it, the crowd rises, and a wave runs round the cavea from the side the blow
	// was struck towards. Hard enough, he reels (the stagger) and a moment later his legs go (UpdateBalance: FallIn).
	const bool bLead = B.A == 0;
	const FVector2D Push = (Def.Pos - Att.Pos).GetSafeNormal();
	// (only the blow that fells him answers the film's cue; a lesser wound leaves it standing for the next blow)
	B.bForceHit = B.bForceHit && !bDecisive;
	++Def.Wounds;
	++Hits; ++B.Hits;
	Excitement = FMath::Min(1.0f, Excitement + (bLead ? 0.55f : 0.35f));
	if (bLead || WaveStrength < 0.5f)
	{
		WaveStrength = 1.0f;
		WaveAngle = FMath::Atan2(Push.Y, Push.X);
	}
	Def.Hurt = 1.0f;
	Def.Recoil.Target = 1.0f;
	Def.JoltDir = Att.AimDir.GetSafeNormal();
	if (bDecisive && Def.Balance == EBalance::Steady)
	{
		// how he goes down (EDefeat): his stagger now, his fall at FallIn; the winner's kick or barge with it (Animate)
		const EDefeat D = ChooseDefeat(B, Att, Def);
		++B.Downs;
		B.LastDown = &Def == &Figures[B.A] ? 0 : 1;
		BeginDefeat(Att, Def, D);
		Def.Balance = EBalance::Stumble;
		Def.BalanceTime = 0.0f;
		Def.Action = &DefeatMove(Def, 0);
		Def.ActionClock = 0.0f;
		Def.FallIn = 0.5f;
		Def.bFallCounted = true;
		Def.PushVel += Push * 30.0f;          // the blow's weight: a short step back, not a shove
		Def.BodyVel += Push * 45.0f;
		Def.PushTime = 0.0f;
		return;
	}
	// a wound he stands: he reels from it and the pair break apart
	Def.Action = &Reacts.FindChecked(Def.Kind)[0];
	Def.ActionClock = 0.25f;
	B.Phase = EPhase::Break;
	B.PhaseTime = 0.0f;
	B.PhaseLength = B.Rand.FRandRange(2.5f, 3.5f);
	B.MovesLeft = 0;
}

AColosseumArena::EDefeat AColosseumArena::ChooseDefeat(const FBout& B, const FFigure& Att, const FFigure& Def) const
{
	// in turn, from a place of the bout's own (the film's four: the kick, the weapon struck away, the barge, then the
	// first pair's second, straight back), skipping what the pair cannot do: a kick wants a board to kick, a disarm
	// a sword in his hand. No draw on the bout's random stream: the fight's course is as it was.
	static const EDefeat Order[4] = {EDefeat::Kick, EDefeat::Disarm, EDefeat::Side, EDefeat::Back};
	const int32 Bout = int32(&B - Bouts.GetData());
	for (int32 k = 0; k < 4; ++k)
	{
		const EDefeat D = Order[(Bout + 3 * B.Downs + k) % 4];
		if (D == EDefeat::Kick && (Def.Kind == EKind::Retiarius || Att.Kind == EKind::Retiarius))
		{
			continue;
		}
		if (D == EDefeat::Disarm && (!HasSword(Def.Kind) || Def.bWeaponOff))
		{
			continue;
		}
		return D;
	}
	return EDefeat::Back;
}

const AColosseumArena::FMove& AColosseumArena::DefeatMove(const FFigure& F, int32 Part) const
{
	const TArray<FMove>& R = Reacts.FindChecked(F.Kind);
	const int32 i = DefeatMoves + 4 * FMath::Clamp(F.Defeat, 0, int32(EDefeat::Num) - 1) + Part;
	return R.IsValidIndex(i) ? R[i] : R[FMath::Min(Part, 3)];
}

void AColosseumArena::BeginDefeat(FFigure& Att, FFigure& Def, EDefeat D, bool bWinner)
{
	Def.Defeat = int32(D);
	const TArray<FVector2D>* Kn = DefeatKneel.Find(Def.Kind);
	Def.DownOff = Kn && Kn->IsValidIndex(int32(D)) ? (*Kn)[int32(D)] : FVector2D::ZeroVector;
	if (bWinner && D == EDefeat::Kick)
	{
		Att.KickClock = 0.0f;
	}
	if (bWinner && D == EDefeat::Side)
	{
		Att.BargeClock = 0.0f;
	}
	if (D == EDefeat::Disarm && !Def.bWeaponOff && HasSword(Def.Kind))
	{
		Def.bThrowWeapon = true;
	}
	static const TCHAR* Names[] = {TEXT("straight back"), TEXT("a kick into his board"), TEXT("his weapon struck from his hand"), TEXT("a barge, aside")};
	UE_LOG(LogTemp, Display, TEXT("Colosseum: t=%.3f fig %d brought down by fig %d: %s"), Clock, int32(&Def - Figures.GetData()), int32(&Att - Figures.GetData()), Names[int32(D)]);
}

namespace
{
	constexpr float FlyRestZ = 3.0f;        // the grip of a weapon lying flat on the sand
	constexpr float FlyBounce = 0.3f, FlyKeep = 0.4f, FlySlide = 600.0f;
}

void AColosseumArena::LaunchWeapon(FFigure& F) const
{
	// struck from his fist: it leaves it where the fist is, turning end over end once on the way, lands 0.65 s later
	// a little ahead of where he will get up to his knee and to his right, bounces (three tenths of its fall's speed
	// back up, four tenths of its speed along), and slides to rest, flat (FlyAt)
	FSkel S;
	Joints(F, S);
	F.bThrowWeapon = false;
	F.bWeaponOff = true;
	F.FlyTime = 0.0f;
	F.FlyFrom = S.Hand[1];
	F.FlyQ0 = FRotationMatrix::MakeFromXZ(S.Blade, S.BladeEdge).ToQuat();
	// (ahead of the right knee he gets up onto, where the rise bends down to it: DefeatMove 2 and 3)
	FVector Rest = World(F, FVector(F.DownOff.X - 8.0f + DisarmRestOff.X, F.DownOff.Y + DisarmRestOff.Y, 0.0f));
	Rest.Z = FlyRestZ;
	const FVector Way = FVector(Rest - F.FlyFrom).GetSafeNormal2D();
	const FVector X1 = FQuat(Up, FMath::DegreesToRadians(-65.0f)).RotateVector(Way.IsNearlyZero() ? -F.FlyFrom.GetSafeNormal2D() : Way);
	F.FlyQ1 = FRotationMatrix::MakeFromXZ(X1, FVector::CrossProduct(Up, X1)).ToQuat();
	const float T1 = F.FlyT1, G = 981.0f;
	const float Vz = (FlyRestZ - float(F.FlyFrom.Z) + 0.5f * G * T1 * T1) / T1;
	const float T2 = 2.0f * FlyBounce * (G * T1 - Vz) / G;
	// along: s (T1 + keep T2) + (keep s)^2 / (2 slide) = the distance
	const float D = float(FVector(Rest - F.FlyFrom).Size2D());
	const float A = FlyKeep * FlyKeep / (2.0f * FlySlide), Bq = T1 + FlyKeep * T2;
	const float Sp = (-Bq + FMath::Sqrt(Bq * Bq + 4.0f * A * D)) / (2.0f * A);
	F.FlyVel = Way * Sp + Up * Vz;
	UE_LOG(LogTemp, Display, TEXT("Colosseum: t=%.3f fig %d's weapon struck from his hand at (%.0f %.0f %.0f), %.0f cm/s, to rest %.0f cm off"),
		Clock, int32(&F - Figures.GetData()), F.FlyFrom.X, F.FlyFrom.Y, F.FlyFrom.Z, F.FlyVel.Size(), D);
}

void AColosseumArena::FFigure::FlyAt(float T, FVector& Grip, FQuat& Q) const
{
	const FVector G(0.0, 0.0, -981.0);
	const float T1 = FlyT1;
	const FVector V1 = FlyVel + G * T1;
	const FVector P1 = FlyFrom + FlyVel * T1 + G * (0.5f * T1 * T1);
	const FVector Vb(FlyKeep * V1.X, FlyKeep * V1.Y, -FlyBounce * V1.Z);
	const float T2 = 2.0f * float(Vb.Z) / 981.0f;
	const FVector X1 = FlyQ1.GetAxisX();
	if (T < T1)
	{
		Grip = FlyFrom + FlyVel * T + G * (0.5f * T * T);
		FVector Axis;
		float Ang;
		(FlyQ1 * FlyQ0.Inverse()).GetNormalized().ToAxisAndAngle(Axis, Ang);
		Q = FQuat(Axis, (Ang + 2.0f * UE_PI) * FMath::Clamp(T / T1, 0.0f, 1.0f)) * FlyQ0;
	}
	else if (T < T1 + T2)
	{
		const float Tb = T - T1;
		Grip = P1 + Vb * Tb + G * (0.5f * Tb * Tb);
		// (the point up off the sand a moment, and down again)
		const FVector Across = FVector::CrossProduct(Up, X1).GetSafeNormal();
		Q = FQuat(Across, -0.35f * FMath::Sin(UE_PI * Tb / FMath::Max(T2, 1e-3f))) * FlyQ1;
	}
	else
	{
		const FVector2D U(Vb.X, Vb.Y);
		const float Sp = float(U.Size());
		const float Ts = FMath::Clamp(T - T1 - T2, 0.0f, Sp / FlySlide);
		const float Dist = Sp * Ts - 0.5f * FlySlide * Ts * Ts;
		Grip = FVector(FVector2D(P1) + U * T2 + U.GetSafeNormal() * Dist, FlyRestZ);
		Q = FlyQ1;
	}
	// no part of it below the sand: the grip, the point and the pommel
	const FVector X = Q.GetAxisX();
	const float Len = Kind == EKind::Thraex ? 38.0f : 47.0f;
	const float Low = FMath::Min3(float(Grip.Z), float((Grip + X * Len).Z), float((Grip - X * 9.0f).Z)) - 1.5f;
	if (Low < 1.0f)
	{
		Grip.Z += 1.0f - Low;
	}
}

void AColosseumArena::AimBlow(FBout& B, FFigure& Att, FFigure& Def, float Dt)
{
	// A blow with a mark: from the move's AimFrom to its Impact the weapon hand is steered to where the point (the
	// sica's: along its curve) lies on the mark, and held there a moment; then let go. The mark is a point of his skin
	// the blade can reach past his shield's edge when the blow is to land, or the face of his shield where it is
	// caught. The attacker is brought as near as his arm and blade need (Short, on the pair's gap).
	const bool bAttack = B.Phase == EPhase::Attack;
	const FMove* M = bAttack ? Att.Action : B.Next;
	auto Fade = [&]()
	{
		Att.AimW *= FMath::Exp(-Dt / 0.06f);
		if (Att.AimW < 0.01f)
		{
			Att.AimW = 0.0f;
			Att.AimPart = -1;
		}
	};
	auto FadeBeat = [&]() { Def.BeatW *= FMath::Exp(-Dt / 0.12f); if (Def.BeatW < 0.01f) Def.BeatW = 0.0f; };
	if (!M || !M->Aim || bOldFeet || (B.Phase != EPhase::Attack && B.Phase != EPhase::Close))
	{
		Fade();
		FadeBeat();
		B.Short = 0.0f;
		return;
	}
	FSkel AS, DS;
	Joints(Att, AS);
	Joints(Def, DS);
	FShape DX, AX;
	BuildShape(DS, DX);
	BuildShape(AS, AX);
	const int32 h = WeaponHand(AS);
	const FVector Sh = AS.Sh[h];
	const FVector2D Tip2 = TipOf(Att.Kind);
	const FVector Fw = Fwd(Att.Yaw), Rt = RightOf(Att.Yaw);
	const FPose AtImpact = M->Sample(M->Impact);
	const FVector D0 = (AtImpact.Blade.X * Fw - AtImpact.Blade.Y * Rt + AtImpact.Blade.Z * Up).GetSafeNormal();
	// how far his shoulder will come forward by Impact (the lunge and the lean), while he is still closing in
	const float Ahead = bAttack ? 0.0f : 0.6f * AtImpact.Lunge + 50.0f * FMath::Sin(FMath::DegreesToRadians(FMath::Max(AtImpact.Lean - Att.Base.Lean, 0.0f)));
	const FVector From = Sh + Fw * Ahead;
	auto TipFrom = [&](const FVector& D, const FVector& Fore)
	{
		FVector E = Fore - D * (Fore | D);
		E = E.SizeSquared() > 1e-4 ? E.GetSafeNormal() : FVector::CrossProduct(D, Rt).GetSafeNormal();
		return D * Tip2.X + E * Tip2.Y;
	};
	// the blade's line to a mark, and the hand there, with the blade at least 40 degrees off the forearm (a fist)
	auto Solve = [&](const FVector& Mark, const FVector& N, FVector& Hand, FVector& D)
	{
		D = ((Mark - From).GetSafeNormal() * 0.65f + D0 * 0.35f).GetSafeNormal();
		const float In = float(D | N);
		if (In > -0.35f)
		{
			D = (D - N * (In + 0.35f)).GetSafeNormal();      // into the surface, not along it
		}
		// (the forearm taken along the arm's line from the shoulder: it does not depend on last tick's hand, so the
		// solve does not chase itself)
		for (int32 k = 0; k < 3; ++k)
		{
			Hand = Mark - TipFrom(D, (Mark - Sh).GetSafeNormal());
			const FVector Fore = (Hand - Sh).GetSafeNormal();
			const float A = FMath::Acos(FMath::Clamp(float(Fore | D), -1.0f, 1.0f));
			const float Lo = FMath::DegreesToRadians(42.0f);
			if (A >= Lo || Att.Kind == EKind::Retiarius || Att.Kind == EKind::Hoplomachus)
			{
				break;
			}
			FVector Across = D - Fore * (Fore | D);
			Across = Across.SizeSquared() > 1e-3 ? Across.GetSafeNormal() : (Up - Fore * (Fore | Up)).GetSafeNormal();
			D = (Fore * FMath::Cos(Lo) + Across * FMath::Sin(Lo)).GetSafeNormal();
		}
		Hand = Mark - TipFrom(D, (Hand - Sh).GetSafeNormal());
		// his own shield in the way of the blade or the forearm: the blow comes over its rim, or round its edge on his
		// sword side, the hand lifted (or carried out) until it is clear
		if (!AX.Slabs.IsEmpty())
		{
			auto Blocked = [&](const FVector& Hd, const FVector& Dd)
			{
				return ThroughShield(AX, Hd + Dd * 6.0f, Mark, 2.5f) || ThroughShield(AX, Sh + (Hd - Sh) * 0.35f, Hd, 5.5f);
			};
			if (Blocked(Hand, D))
			{
				const FVector Ways[2] = {Up, Rt};
				bool bDone = false;
				for (int32 k = 1; k <= 5 && !bDone; ++k)
				{
					for (const FVector& W : Ways)
					{
						const FVector Lift = Hand + W * (10.0f * k);
						const FVector D2 = (Mark - Lift).GetSafeNormal();
						const FVector H2 = Mark - TipFrom(D2, (Lift - Sh).GetSafeNormal());
						if (!Blocked(H2, D2))
						{
							Hand = H2;
							D = D2;
							bDone = true;
							break;
						}
					}
				}
			}
		}
	};
	FVector Mark = FVector::ZeroVector, N = FVector::UpVector, Hand = FVector::ZeroVector, D = D0;
	int32 Part = -1;
	bool bSeen = false;
	FVector BodyAt = DS.Pelvis + DS.Spine * 20.0f, BodyN = (From - BodyAt).GetSafeNormal();
	bool bFirst = true;
	for (EAim A : MarksFor(EAim(M->Aim == uint8(EAim::Shield) ? uint8(EAim::Flank) : M->Aim)))
	{
		FVector Mk, Nk, Hk, Dk;
		int32 Pk;
		if (!BodyMark(A, DS, DX, From, Mk, Nk, Pk))
		{
			continue;
		}
		if (bFirst)
		{
			BodyAt = Mk;
			BodyN = Nk;
			bFirst = false;
		}
		if (!B.bWillHit)
		{
			break;
		}
		// a little into the skin: the point goes in (the solve stops it at the surface)
		Solve(Mk - Nk * 1.0f, Nk, Hk, Dk);
		// (closing in, his guard is not yet beaten: the mark is taken as it will be, past the shield)
		if (!bAttack || !ThroughShield(DX, Hk + Dk * 6.0f, Mk - Nk * 1.0f, 2.0f))
		{
			Mark = Mk - Nk * 1.0f; N = Nk; Hand = Hk; D = Dk; Part = Pk; bSeen = true;
			break;
		}
	}
	// a blow that is to land beats his guard: his shield is carried off the blade's line to the mark (aside to his
	// left, up, down, or to his right, whichever is least and clears the line), with the blow's timing a little ahead
	// of it, and comes back after. Tried on his shield's slabs moved by each candidate, against the line from where
	// the hand will be to the mark.
	{
		FBoard Bd;
		FVector Beat = FVector::ZeroVector;
		if (B.bWillHit && !DS.bShieldDropped && Def.BeatW < 0.05f && BoardOf(Def.Kind, Bd))
		{
			FVector Mk, Nk, Hk, Dk;
			int32 Pk;
			const EAim A0 = MarksFor(EAim(M->Aim == uint8(EAim::Shield) ? uint8(EAim::Flank) : M->Aim))[0];
			if (BodyMark(A0, DS, DX, From, Mk, Nk, Pk))
			{
				Solve(Mk - Nk * 1.0f, Nk, Hk, Dk);
				const FVector F = DS.ShieldF.GetSafeNormal(), U = DS.ShieldU.GetSafeNormal(), R = FVector::CrossProduct(U, F).GetSafeNormal();
				const FVector Now = Def.BeatVec * Def.BeatW;
				// (the line's start: a little behind the hand, so the arm's way in is clear too)
				const FVector L0 = Hk - Dk * 10.0f, L1 = Mk;
				auto Clear = [&](const FVector& V)
				{
					FShape Moved;
					for (const FSlab& Sl : DX.Slabs)
					{
						FSlab M2 = Sl;
						M2.C += V - Now;
						Moved.Slabs.Add(M2);
					}
					return !ThroughShield(Moved, L0, L1, 6.0f);
				};
				if (!Clear(FVector::ZeroVector))
				{
					// (the film's cue: knocked as wide as it takes)
					const float Most = B.bForceHit ? 80.0f : 50.0f;
					const FVector Dirs[4] = {-R, U, -U, R};
					const float Cost[4] = {1.0f, 1.1f, 1.4f, 1.7f};
					float Best = 1e9f;
					for (int32 d = 0; d < 4; ++d)
					{
						for (float Mag = 20.0f; Mag <= Most + 0.1f; Mag += 10.0f)
						{
							if (Mag * Cost[d] >= Best)
							{
								break;
							}
							if (Clear(Dirs[d] * Mag))
							{
								Best = Mag * Cost[d];
								Beat = Dirs[d] * Mag;
								break;
							}
						}
					}
					if (Beat.IsNearlyZero())
					{
						Beat = -R * Most;
					}
				}
			}
		}
		// (chosen before the beat starts and kept through it, so the board goes one way)
		if (B.bWillHit && Def.BeatW < 0.05f)
		{
			Def.BeatVec = Beat;
		}
		if (bAttack && B.bWillHit)
		{
			const float T = Att.ActionClock, T1 = M->Impact - 0.08f, T0 = FMath::Max(0.0f, FMath::Min(M->AimFrom, T1 - 0.05f) - 0.05f), Th = M->Impact + 0.3f;
			Def.BeatW = T < T0 ? 0.0f : T < T1 ? Smooth((T - T0) / (T1 - T0)) : T < Th ? 1.0f : 1.0f - Smooth((T - Th) / 0.35f);
		}
		else
		{
			FadeBeat();
		}
	}
	if (!bSeen)
	{
		// caught on his shield, on the blow's line to his body (no shield: the blow falls short of him)
		if (ShieldMark(DS, From, BodyAt, Mark, N))
		{
			Part = PSlab;
		}
		else
		{
			Mark = BodyAt + BodyN * 12.0f;
			N = BodyN;
			Part = -1;
		}
		Solve(Mark, N, Hand, D);
	}
	Att.AimMark = Mark;
	Att.AimPart = Part;
	// (followed, not jumped to: the mark moves with him and his guard)
	if (Att.AimW <= 0.0f)
	{
		Att.AimHand = Hand;
		Att.AimDir = D;
	}
	else if (bAttack)
	{
		const float K = 1.0f - FMath::Exp(-Dt / 0.035f);
		Att.AimHand += (Hand - Att.AimHand) * K;
		Att.AimDir = (Att.AimDir + (D - Att.AimDir) * K).GetSafeNormal();
	}
	if (bAttack && Att.ActionClock < M->Impact + (B.bWillHit ? 0.2f : 0.02f))
	{
		B.bMarkSeen = bSeen;
	}
	// how much nearer he must be: his arm reaches 50 cm from the shoulder (the drawn arm's length, a little short of
	// straight); before Impact only
	const float Need = float(FVector::Dist(Hand, From)) - 48.0f;
	B.Need = bSeen ? Need : 0.0f;
	const float Base = M->Gap - M->Close * Smooth(FMath::Clamp((bAttack ? Att.ActionClock : 0.0f) / FMath::Max(M->Length(), 0.01f), 0.0f, 1.0f));
	const bool bBefore = !bAttack || Att.ActionClock < M->Impact + (B.bWillHit ? 0.2f : 0.0f);
	if (bBefore)
	{
		// (negative: he stands off a little, so that the arm is out at the blow, not cramped at the shoulder)
		const float Want = FMath::Clamp(Base - (B.Gap - Need), Tip2.X > 100.0f ? -15.0f : -40.0f, Tip2.X > 100.0f ? 150.0f : 90.0f);
		B.Short += (Want - B.Short) * (1.0f - FMath::Exp(-Dt / 0.06f));
	}
	if (!bAttack)
	{
		// closing in for the next blow: the last one's steer dies away (on its own hand) rather than snapping off
		Fade();
		return;
	}
	const float T = Att.ActionClock, T0 = FMath::Min(M->AimFrom, M->Impact - 0.05f), T1 = M->Impact;
	const float Th = T1 + (B.bWillHit ? 0.22f : 0.12f), Tf = Th + 0.22f;
	Att.AimW = T < T0 ? 0.0f : T < T1 ? Smooth((T - T0) / (T1 - T0)) : T < Th ? 1.0f : 1.0f - Smooth((T - Th) / (Tf - Th));
}

void AColosseumArena::SolveContact(FBout& B, float Dt)
{
	// The two men of a pair as capsules, boards and blades (BuildShape). Nothing of one may pass into the other, and
	// nothing of a man into his own shield. Each pass finds what overlaps and moves the part that gives: a blade (its
	// hand) out of what it meets, a forearm or fist the same, a shield's lower edge swung forward off his own legs or
	// the board moved off his body; bodies and boards against each other push the two men apart. The hands' moves die
	// away over 0.12 s once they are no longer needed. The last pass only measures.
	FFigure* Fig[2] = {&Figures[B.A], &Figures[B.B]};
	const float Decay = FMath::Exp(-Dt / 0.12f);
	for (FFigure* F : Fig)
	{
		F->HandFix[0] *= Decay;
		F->HandFix[1] *= Decay;
		const float Back = FMath::DegreesToRadians(70.0f) * Dt;
		F->ShieldSwing = F->ShieldSwing > 0.0f ? FMath::Max(0.0f, F->ShieldSwing - Back) : FMath::Min(0.0f, F->ShieldSwing + Back);
	}
	const bool bNear = FVector2D::Distance(Fig[0]->Body, Fig[1]->Body) < 420.0f;
	FSkel S[2];
	FShape X[2];
	TArray<FContact, TInlineAllocator<16>> Cs;
	// (margins cover what the capsules and the five flat slabs leave out of the drawn kit: the boards' curve between
	// slabs and their raised rims, a blade's guard; measured against the drawn kit, tools in renders/glad_contact)
	constexpr float OwnBodyMargin = 2.0f, OwnBladeMargin = 3.0f, BodyMargin = 1.5f, BladeMargin = 1.5f;
	constexpr int32 Passes = 5;
	float OwnClear[2] = {1e9f, 1e9f};
	int32 OwnPart[2] = {-1, -1};
	float Clear = 1e9f;
	int32 ClearA = -1, ClearB = -1;
	auto IsLeg = [](int32 P) { return P >= PThighL && P <= PFootR; };
	for (int32 Pass = 0; Pass <= Passes; ++Pass)
	{
		const bool bMeasure = Pass == Passes;
		for (int32 i = 0; i < 2; ++i)
		{
			Joints(*Fig[i], S[i]);
			BuildShape(S[i], X[i]);
		}
		bool bAny = false;
		// his own shield
		for (int32 i = 0; i < 2; ++i)
		{
			FFigure& F = *Fig[i];
			if (X[i].Slabs.IsEmpty())
			{
				continue;
			}
			const FVector U = S[i].ShieldU.GetSafeNormal(), Fn = S[i].ShieldF.GetSafeNormal();
			const FVector Grip = S[i].Hand[0];
			// the shield arm nearly straight: the board cannot be held further off, so it is swung instead
			const bool bReach = FVector::Dist(S[i].Hand[0], S[i].Sh[0]) > 50.0f;
			float Swing = 0.0f, SwingTop = 0.0f;
			FVector MoveShield = FVector::ZeroVector, MoveHand = FVector::ZeroVector;
			for (const FCap& C : X[i].Caps)
			{
				if (C.Part == PUpperL || C.Part == PForeL || C.Part == PFistL || C.Part == PBoss)
				{
					continue;     // the arm that holds it, and its own boss
				}
				for (const FSlab& Sl : X[i].Slabs)
				{
					const float OwnMargin = C.Part == PWeapon ? OwnBladeMargin : OwnBodyMargin;
					const float Reach = 0.5f * float(FVector::Dist(C.A, C.B)) + float(Sl.H.Size()) + C.R + OwnMargin;
					if (FVector::DistSquared(0.5f * (C.A + C.B), Sl.C) > FMath::Square(Reach + (bMeasure ? 20.0f : 0.0f)))
					{
						continue;
					}
					FVector N, At;
					const float G = CapSlab(C, Sl, N, At);
					if (bMeasure)
					{
						if (G < OwnClear[i]) { OwnClear[i] = G; OwnPart[i] = C.Part; }
						continue;
					}
					if (G >= OwnMargin)
					{
						continue;
					}
					bAny = true;
					const float Depth = OwnMargin - G;
					const float Below = -float((At - Grip) | U);
					if (C.Part == PWeapon || C.Part == PForeR || C.Part == PFistR)
					{
						// his own blade or sword hand against the back of his board: the hand moves (the blade drawn back along itself)
						// (a blade lying along the board is moved straight off it)
						// (in a blow steered to its mark the shield gives instead: lowered and pushed off the blade's way, as a
						// man striking over his rim drops it)
						if (F.AimW > 0.3f)
						{
							const FVector V = -N * Depth;
							MoveShield = V.SizeSquared() > MoveShield.SizeSquared() ? V : MoveShield;
							continue;
						}
						const float Al = float(FMath::Abs(S[i].Blade | N));
						const FVector V = C.Part == PWeapon && Al > 0.5f ? -S[i].Blade * FMath::Min(Depth / Al, 25.0f) : N * Depth;
						MoveHand = V.SizeSquared() > MoveHand.SizeSquared() ? V : MoveHand;
					}
					else if (IsLeg(C.Part) && bReach && Below > 15.0f && S[i].Pelvis.Z > 50.0)
					{
						Swing = FMath::Max(Swing, FMath::Atan2(Depth * 1.25f, Below));
					}
					else
					{
						// anything of him behind the board: the board held further off him (along its own face's normal); in
						// front of it or past its edge: moved the shortest way off
						const float Back = float(N | Fn);
						FVector V = Back < -0.3f ? Fn * (Depth / FMath::Max(-Back, 0.5f)) : -N * Depth;
						if ((C.Part == PHead || C.Part == PCrest) && Back < -0.3f)
						{
							// his helmet behind the board: the rim lowered below his eyes, as he looks over it, if that is less
							// than holding it off (or the arm cannot hold it further off)
							const float Top = float((Sl.C | U)) + float(Sl.H.Z);
							const float Drop = Top - (float(At | U) - C.R) + OwnMargin;
							// (not into the sand: its lower edge kept 3 cm up)
							const float Room = float(Sl.C.Z) - float(Sl.H.Z) * float(FMath::Abs(U.Z)) - 3.0f;
							const float Above = -Below;
							if (Drop > 0.0f && Drop < 50.0f && Drop < Room && (bReach || Drop < 1.5f * V.Size()))
							{
								V = -U * Drop;
							}
							else if (bReach && Above > 15.0f)
							{
								// the arm is out and the rim can go no lower: its top tipped forward, off his helmet
								SwingTop = FMath::Min(SwingTop, -FMath::Atan2(Depth * 1.25f, Above));
								continue;
							}
						}
						MoveShield = V.SizeSquared() > MoveShield.SizeSquared() ? V : MoveShield;
					}
				}
			}
			if (!bMeasure)
			{
				F.ShieldSwing = FMath::Clamp(F.ShieldSwing + Swing + SwingTop, FMath::DegreesToRadians(-20.0f), FMath::DegreesToRadians(25.0f));
				F.HandFix[0] = (F.HandFix[0] + MoveShield).GetClampedToMaxSize(48.0f);
				F.HandFix[1] = (F.HandFix[1] + MoveHand).GetClampedToMaxSize(30.0f);
			}
		}
		// the two men
		if (bNear)
		{
			Cs.Reset();
			// (a push kick's leg is not kept off the board it is driven into: the sole meets the face, and the kick
			// itself drives him back, Animate)
			const bool bKick0 = Fig[0]->KickClock >= 0.0f && Fig[0]->Shown.Kick > 0.02f, bKick1 = Fig[1]->KickClock >= 0.0f && Fig[1]->Shown.Kick > 0.02f;
			auto KickLeg = [](int32 P) { return P == PThighR || P == PShinR || P == PFootR; };
			Contacts(X[0], X[1], BodyMargin, [&](int32 Pa, int32 Pb) { return !(bKick0 && KickLeg(Pa)) && !(bKick1 && KickLeg(Pb)); }, Cs);
			if (Cs.Num())
			{
				FVector Hand[2][2] = {{FVector::ZeroVector, FVector::ZeroVector}, {FVector::ZeroVector, FVector::ZeroVector}};
				FVector Sep = FVector::ZeroVector;
				// (each pass moves a part at most 8 cm: four passes and the next tick finish a deep one without a jump)
				auto Keep = [](FVector& Into, const FVector& V0) { const FVector V = V0.GetClampedToMaxSize(8.0f); if (V.SizeSquared() > Into.SizeSquared()) Into = V; };
				for (const FContact& C : Cs)
				{
					const bool WA = C.PartA == PWeapon, WB = C.PartB == PWeapon;
					if (bMeasure)
					{
						if (C.Gap < Clear) { Clear = C.Gap; ClearA = C.PartA; ClearB = C.PartB; }
						continue;
					}
					const float Margin = WA || WB ? BladeMargin : BodyMargin;
					if (C.Gap >= Margin)
					{
						continue;
					}
					bAny = true;
					const float Depth = Margin - C.Gap;
					const FVector V = C.N * Depth;      // moves the first man's part out of the second's
					if (WA || WB)
					{
						// a blade stopped where it meets: drawn back along itself (the hand can always come back; it cannot
						// always reach further out), out of the board or the body; blades crossed: each gives half
						const float Share = WA && WB ? 0.5f : 1.0f;
						auto Back = [&](int32 i, const FVector& Out)
						{
							const FVector Bl = S[i].Kind == EKind::Retiarius && S[i].Net >= 0.5f ? (S[i].Hand[0] - S[i].Hand[1]).GetSafeNormal() : S[i].Blade;
							const float Along = float(FMath::Abs(Bl | Out.GetSafeNormal()));
							return Along > 0.5f ? FVector(-Bl * FMath::Min(Out.Size() * Share / Along, 30.0f)) : FVector(Out * Share);
						};
						if (WA) Keep(Hand[0][WeaponHand(S[0])], Back(0, V));
						if (WB) Keep(Hand[1][WeaponHand(S[1])], Back(1, -V));
					}
					else if (C.PartA == PForeR || C.PartA == PFistR) Keep(Hand[0][1], V);
					else if (C.PartA == PForeL || C.PartA == PFistL) Keep(Hand[0][0], V);
					else if (C.PartB == PForeR || C.PartB == PFistR) Keep(Hand[1][1], -V);
					else if (C.PartB == PForeL || C.PartB == PFistL) Keep(Hand[1][0], -V);
					else Keep(Sep, V);
				}
				if (!bMeasure)
				{
					for (int32 i = 0; i < 2; ++i)
					{
						const bool bTwo = S[i].Kind == EKind::Retiarius && S[i].Net >= 0.5f;
						for (int32 s = 0; s < 2; ++s)
						{
							FVector V = Hand[i][s];
							if (bTwo && s == 1)
							{
								V = Hand[i][1].SizeSquared() > Hand[i][0].SizeSquared() ? Hand[i][1] : Hand[i][0];
								Fig[i]->HandFix[0] = (Fig[i]->HandFix[0] + V).GetClampedToMaxSize(40.0f);   // the shaft in both hands moves as one
							}
							if (!V.IsNearlyZero())
							{
								Fig[i]->HandFix[s] = (Fig[i]->HandFix[s] + V).GetClampedToMaxSize(45.0f);
							}
						}
					}
					// bodies and boards: the two men pushed apart along the ground (a man down hardly moves)
					FVector2D Push(Sep.X, Sep.Y);
					if (!Push.IsNearlyZero())
					{
						const float Len = float(Push.Size());
						const FVector2D Dir = Push / Len;
						const float Need = float(Sep.Size()) / FMath::Max(float(FMath::Abs(Sep.GetSafeNormal() | FVector(Dir, 0.0))), 0.5f);
						const bool bDown0 = Fig[0]->Balance >= EBalance::Falling, bDown1 = Fig[1]->Balance >= EBalance::Falling;
						const float W0 = bDown0 == bDown1 ? 0.5f : bDown0 ? 0.1f : 0.9f;
						for (int32 i = 0; i < 2; ++i)
						{
							const FVector2D Move = Dir * (Need * (i == 0 ? W0 : -(1.0f - W0)));
							Fig[i]->Body += Move;
							Fig[i]->Pos += Move;
						}
						B.Gap = FMath::Max(B.Gap, float(FVector2D::Distance(Fig[0]->Pos, Fig[1]->Pos)));
					}
				}
			}
		}
		if (!bAny && !bMeasure)
		{
			Pass = Passes - 1;     // nothing left to move: straight to the measure
		}
	}
	// the blade at its mark, from just before Impact until it is judged
	FFigure& Att = *Fig[B.Attacker];
	if (B.Phase == EPhase::Attack && Att.Action && Att.Action->Aim && Att.ActionClock >= Att.Action->Impact - 0.05f && (B.Judge >= 0.0f || !B.bLanded))
	{
		const int32 a = B.Attacker, d = 1 - B.Attacker;
		const FCap* Mark = Att.AimPart >= 0 && Att.AimPart < PSlab ? PartCap(X[d], Att.AimPart) : nullptr;
		for (const FCap& W : X[a].Caps)
		{
			if (W.Part != PWeapon)
			{
				continue;
			}
			FVector N, At;
			if (Mark)
			{
				B.BladeGap = FMath::Min(B.BladeGap, CapCap(W, *Mark, N, At));
			}
			for (const FSlab& Sl : X[d].Slabs)
			{
				B.ShieldGap = FMath::Min(B.ShieldGap, CapSlab(W, Sl, N, At));
			}
		}
	}
	B.Clear = Clear;
	static const bool bRunLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumRunLog"));
	if (bRunLog)
	{
		UE_LOG(LogTemp, Display, TEXT("ClearLog t=%.3f bout %d ph %d near %.1f parts %d %d own %.1f %d %.1f %d swing %.0f %.0f fix %.1f %.1f %.1f %.1f aim %.2f"), Clock,
			int32(&B - Bouts.GetData()), int32(B.Phase), bNear ? Clear : 999.0f, ClearA, ClearB, OwnClear[0], OwnPart[0], OwnClear[1], OwnPart[1],
			FMath::RadiansToDegrees(Fig[0]->ShieldSwing), FMath::RadiansToDegrees(Fig[1]->ShieldSwing), Fig[0]->HandFix[0].Size(), Fig[0]->HandFix[1].Size(),
			Fig[1]->HandFix[0].Size(), Fig[1]->HandFix[1].Size(), Att.AimW);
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
			const float Away = float(FVector2D::Distance(F->Pos, F->Goal));
			// called back to the line, a man who was appealing on one knee, or resting, gets up and stands with the
			// rest (he sets off once he is on his feet)
			F->Appeal.Target = F->Rest.Target = 0.0f;
			const bool bUp = F->Appeal.Value < 0.15f;
			// back to his place in the line: at a jog from across the arena, at a walk from a few metres (the pace
			// is chosen as he sets off and kept), slowing into his place at 2 m/s2; a man in his place stands
			if (bOldFeet)
			{
				F->Travel = 0.0f;
				F->MaxSpeed = FMath::Clamp(90.0f + 1.4f * Away, 120.0f, 320.0f);
			}
			else
			{
				F->Travel = Away < 25.0f || !bUp ? 0.0f : F->Travel > 0.0f ? F->Travel : Away > 600.0f ? 300.0f : Away > 60.0f ? 140.0f : 0.0f;
				F->MaxSpeed = F->Travel > 0.0f ? FMath::Min(F->Travel, FMath::Sqrt(2.0f * 200.0f * Away + 30.0f * 30.0f)) : 120.0f;
			}
			// facing the way he goes until the last steps, then the box
			F->GoalYaw = Away > (bOldFeet ? 120.0f : 30.0f) ? YawTo(F->Pos, F->Goal) : YawTo(F->Pos, ImperialBox);
			F->Salute.Target = SaluteUp(*F) ? 1.0f : 0.25f;
		}
		B.Mid = 0.5f * (FA.Pos + FB.Pos);
		return;
	}
	if (B.Phase == EPhase::Approach && !B.bGone)
	{
		// after the call the weapons stay up until the shout is over (Tick brings them down), and a pair turns to go
		// only once both men stand at attention again, the weapons down and still, and a beat has passed
		bool bDown = !bSaluteRaised;
		for (FFigure* F : Fig)
		{
			bDown &= !SaluteUp(*F) && F->Salute.Value < 0.27f && FMath::Abs(F->Salute.Velocity) < 0.3f;
		}
		B.AtEase = bDown ? B.AtEase + Dt : 0.0f;
		B.bGone = bOldFeet || B.AtEase >= B.Beat + B.Depart;
		if (B.bGone && B.Beat > 0.0f)
		{
			UE_LOG(LogTemp, Display, TEXT("Colosseum: bout %d turns to go at %.2f s"), int32(&B - Bouts.GetData()), Clock);
		}
	}
	for (FFigure* F : Fig)
	{
		// after the call a pair that has not yet turned to go stands to attention (the weapons up while the shout lasts)
		F->Salute.Target = !bOldFeet && B.Phase == EPhase::Approach && !B.bGone ? (SaluteUp(*F) ? 1.0f : 0.25f) : 0.0f;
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
				Down.Action = Down.Defeat >= 0 ? &DefeatMove(Down, 3) : &DR[3];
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
				Down.Action = Down.Defeat >= 0 ? &DefeatMove(Down, 2) : &DR[2];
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
		const bool bGone = B.bGone;
		const float Walk = FMath::Atan2(To.Y, To.X);
		Speed = bOldFeet ? 190.0f : 1.15f * B.ApproachSpeed + 40.0f;
		if (bOldFeet)
		{
			B.Mid += To.GetSafeNormal() * FMath::Min(D, 140.0f * Dt);
			B.Orbit += FMath::FindDeltaAngleRadians(B.Orbit, D > 150.0f ? Walk + UE_HALF_PI : B.Orbit) * (1.0f - FMath::Exp(-Dt * 1.5f));
			B.GapGoal = D > 150.0f ? 180.0f : B.Range;
			if (D < 40.0f)
			{
				B.Phase = EPhase::Circle;
				B.PhaseTime = 0.0f;
				B.PhaseLength = B.Rand.FRandRange(1.5f, 3.5f);
			}
			break;
		}
		// Their way has two parts. Abreast and straight, to a point one turn's radius short of their place, each man
		// a little outside where he will stand: the planned middle sets off once the pair have turned to go, picks
		// up their pace at 2.8 m/s2 and slows at 2.2 m/s2 to the speed the turn is entered at. Then a quarter turn
		// inward over their last two or three strides, still slowing: each man's way curves towards the other, so he
		// comes to his place facing him and nearly stopped, with no halt and no turn on the spot.
		const float ArcIn = FMath::Sqrt(2.0f * 220.0f * UE_HALF_PI * ArcRadius + ArcOut * ArcOut);
		if (B.Arc < 0.0f)
		{
			const float Left = FMath::Max(D - ArcRadius, 0.0f);
			const float Facing = FMath::Min(FMath::Cos(FMath::DegreesToRadians(FMath::FindDeltaAngleDegrees(FA.Yaw, FA.GoalYaw))),
				FMath::Cos(FMath::DegreesToRadians(FMath::FindDeltaAngleDegrees(FB.Yaw, FB.GoalYaw))));
			const float PaceWant = !bGone || Facing < 0.5f ? 0.0f : FMath::Min(B.ApproachSpeed, FMath::Sqrt(2.0f * 220.0f * Left + ArcIn * ArcIn));
			B.Pace = FMath::Min(PaceWant, B.Pace + 280.0f * Dt);
			if (Ahead < 150.0f)
			{
				B.Mid += To.GetSafeNormal() * FMath::Min(Left, B.Pace * Dt);
			}
			B.Orbit += FMath::FindDeltaAngleRadians(B.Orbit, bGone ? Walk + UE_HALF_PI : B.Orbit) * (1.0f - FMath::Exp(-Dt * 1.5f));
			// they open out as they go, half a metre for every metre, to the turn's width
			B.GapGoal = bGone ? FMath::Min(B.Range + 2.0f * ArcSide, FMath::Max(B.GapGoal, 200.0f + 0.5f * (B.Far - D))) : B.GapGoal;
			if (bGone && Left < 1.0f)
			{
				B.Arc = 0.0f;
				B.ArcDir = To.GetSafeNormal();
				B.ArcGap = FMath::Max(B.Gap, B.Range);
			}
		}
		else
		{
			B.Pace = FMath::Sqrt(2.0f * 220.0f * ArcRadius * FMath::Max(UE_HALF_PI - B.Arc, 0.0f) + ArcOut * ArcOut);
			if (Ahead < 150.0f)
			{
				B.Arc = FMath::Min(B.Arc + B.Pace / ArcRadius * Dt, UE_HALF_PI);
			}
			B.Mid = B.Home - B.ArcDir * (ArcRadius * (1.0f - FMath::Sin(B.Arc)));
			B.Gap = B.GapGoal = B.Range + (B.ArcGap - B.Range) * FMath::Cos(B.Arc);
			if (B.Arc > 1.45f)
			{
				B.Phase = EPhase::Circle;
				B.PhaseTime = 0.0f;
				B.PhaseLength = B.Rand.FRandRange(1.5f, 3.5f);
			}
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
		if (B.IntentFor != B.Next)
		{
			// A blow with a mark on him (AimBlow): whether it gets through is decided as the striker starts to close
			// in, so that he closes to the distance that blow needs (a landing blow: arm's length past the beaten guard)
			B.IntentFor = B.Next;
			B.bWillHit = B.bDecisive = false;
			if (B.Next->Aim && !bOldFeet)
			{
				const bool bShieldOnly = B.Next->Aim == uint8(EAim::Shield);
				B.bWillHit = !bShieldOnly && (B.bForceHit || B.Rand.FRand() < B.Next->Hit);
				// (only the film's cue fells a man: a blow of the run of the fight that lands wounds and staggers him;
				// the draw is kept, so the course of the fight is otherwise as it was)
				if (B.bWillHit && !B.bForceHit)
				{
					B.Rand.FRand();
				}
				B.bDecisive = B.bWillHit && B.bForceHit;
			}
		}
		// (an aimed blow: once its Short has settled, a few ticks in)
		// (a blow that is to land: not until his arm can reach the mark)
		if ((FMath::Abs(B.Gap - (B.Next->Gap - (B.Next->Aim ? B.Short : 0.0f))) < (B.Next->Aim ? 10.0f : 15.0f) && (!B.Next->Aim || bOldFeet || B.PhaseTime > 0.2f)
			&& (!B.bWillHit || bOldFeet || (B.Need < 4.0f && FMath::Abs(B.Gap - B.GapGoal) < 8.0f))) || B.PhaseTime > (B.bWillHit ? 2.0f : 1.2f))
		{
			Play(Att, B.Next);
			B.bLanded = false;
			B.Phase = EPhase::Attack;
			B.PhaseTime = 0.0f;
			B.IntentFor = nullptr;
			B.Judge = -1.0f;
			B.BladeGap = B.ShieldGap = 1e9f;
			B.bMarkSeen = false;
			if (B.Next->Aim && !bOldFeet)
			{
				// Beaten, he covers the wrong line (the shield goes up for a low blow, down for a high one) and the blade
				// lands on its mark; otherwise his cover is on the blow's line and it stops on his shield. He no longer
				// steps back out of it: a blow is met at the distance it is made from.
				const int32 Line = B.bWillHit ? (B.Next->Line == 0 ? 2 : 0) : B.Next->Line;
				const FMove* C = (Def.Kind == EKind::Retiarius && Def.bHasNet) ? &DefCovers[4] : &DefCovers[FMath::Clamp(Line, 0, 2)];
				Def.Action = C;
				Def.ActionClock = -FMath::Max(0.0f, B.Next->Impact - C->Impact);
				UE_LOG(LogTemp, Display, TEXT("BlowLog t=%.3f bout %d att %d move %s mark %d intent %s"), Clock, int32(&B - Bouts.GetData()), B.Attacker == 0 ? B.A : B.B,
					*B.Next->Name, int32(B.Next->Aim), B.bDecisive ? TEXT("down") : B.bWillHit ? TEXT("hit") : TEXT("block"));
				AddFightKey(int32(&B - Bouts.GetData()), FString::Printf(TEXT("att %d move %s mark %d intent %s"), B.Attacker == 0 ? B.A : B.B, *B.Next->Name, int32(B.Next->Aim),
					B.bDecisive ? TEXT("down") : B.bWillHit ? TEXT("hit") : TEXT("block")));
			}
			else if (B.Next->bStrike || B.Next->Name == TEXT("net cast"))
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
			// the move is over: chain another, counter, or back to circling (fighting.md: 70% break apart); the film's
			// cue waiting: its blow at once
			if (B.bForceHit && !bOldFeet)
			{
				StartAttack(B);
			}
			else if (B.MovesLeft > 0)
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
				B.Next = Pick(Attacks.FindChecked(NewAtt.Kind), NewAtt.Kind == EKind::Retiarius, NewAtt.bHasNet, B.bForceHit, B.Rand);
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
		// the gap follows the move: a press or a rush closes it, the defender's step back opens it; a blow with a mark
		// brings the attacker in as near as it needs (AimBlow), until it has landed
		const float U = FMath::Clamp(Att.ActionClock / FMath::Max(M->Length(), 0.01f), 0.0f, 1.0f);
		B.GapGoal = M->Gap - M->Close * Smooth(U) - (M->Aim ? B.Short : 0.0f);
		if (Def.Action == &DefCovers[3] || (Def.Kind == EKind::Retiarius && Def.Action == &DefCovers[4]))
		{
			B.GapGoal += 35.0f * Smooth(Def.ActionClock / 0.4f);
		}
		Speed = M->Name == TEXT("rush") ? 300.0f : 220.0f;
		if (!B.bLanded && Att.ActionClock >= M->Impact)
		{
			Land(B, Att, Def);
		}
		if (B.Judge >= 0.0f)
		{
			B.Judge -= Dt;
			if (B.Judge < 0.0f || (B.bWillHit && B.bMarkSeen && B.BladeGap < 4.0f))
			{
				B.Judge = -1.0f;
				// what the blade met, measured from Impact on (SolveContact): its mark, his shield, or nothing
				const bool bHit = B.bWillHit && B.bMarkSeen && B.BladeGap < 4.0f;
				const bool bCaught = !bHit && B.ShieldGap < 3.0f;
				UE_LOG(LogTemp, Display, TEXT("BlowLog t=%.3f bout %d att %d move %s %s mark gap %.1f shield gap %.1f seen %d"), Clock, int32(&B - Bouts.GetData()),
					B.Attacker == 0 ? B.A : B.B, *M->Name, bHit ? (B.bDecisive ? TEXT("lands, down") : TEXT("lands")) : bCaught ? TEXT("caught on the shield") : TEXT("short"),
					B.BladeGap, B.ShieldGap, int32(B.bMarkSeen));
				{
					FSkel AS;
					Joints(Att, AS);
					const int32 h = WeaponHand(AS);
					UE_LOG(LogTemp, Display, TEXT("BlowLog t=%.3f bout %d   reach %.1f (hand from shoulder %.1f) short %.1f gap %.1f goal %.1f fix %.1f aim %.2f hand off its mark %.1f beat %.1f"), Clock, int32(&B - Bouts.GetData()),
						FVector::Dist(Att.AimHand, AS.Sh[h]), FVector::Dist(AS.Hand[h], AS.Sh[h]), B.Short, B.Gap, B.GapGoal, Att.HandFix[h].Size(), Att.AimW,
						FVector::Dist(AS.Hand[h], Att.AimHand), (Def.BeatVec * Def.BeatW).Size());
				}
				if (bHit)
				{
					Wound(B, Att, Def, B.bDecisive);
				}
				else if (bCaught)
				{
					// the board knocked back along the blow, he gives a little ground, and the crowd hears it
					Def.JoltDir = Att.AimDir.GetSafeNormal();
					Def.Jolt.Target = IsHeavy(Att.Kind) ? 7.0f : 5.5f;
					Def.Recoil.Target = FMath::Max(Def.Recoil.Target, 0.3f);
					B.GiveGround = 0.3f;
					B.GiveDir = (Def.Pos - Att.Pos).GetSafeNormal();
					++Clashes; ++B.Clashes;
					Excitement = FMath::Min(1.0f, Excitement + (B.A == 0 ? 0.06f : 0.03f));
				}
			}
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
				F->Defeat = -1;      // (DownOff is let go once he is up from the appeal: Animate)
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
	if (!bOldFeet)
	{
		// the blow in train with a mark on him (AimBlow): while closing in and up to Impact
		FFigure& Striker = B.Attacker == 0 ? FA : FB;
		AimBlow(B, Striker, B.Attacker == 0 ? FB : FA, Dt);
		{
			// the other man's last steer (a counter turned it round) dies away
			FFigure& Other = B.Attacker == 0 ? FB : FA;
			Other.AimW = Other.AimW * FMath::Exp(-Dt / 0.06f);
			Other.AimW = Other.AimW < 0.01f ? 0.0f : Other.AimW;
		}
		if (B.Phase == EPhase::Close && B.Next && B.Next->Aim)
		{
			B.GapGoal = B.Next->Gap - B.Short;
		}
		// a blow caught on the shield: he gives ground under it, and the attacker follows
		if (B.GiveGround > 0.0f)
		{
			B.Mid += B.GiveDir * (50.0f * FMath::Min(Dt, B.GiveGround));
			B.GiveGround -= Dt;
		}
	}
	const bool bAimed = !bOldFeet && (B.Phase == EPhase::Close || B.Phase == EPhase::Attack) && B.Short != 0.0f;
	B.Gap += (B.GapGoal - B.Gap) * (1.0f - FMath::Exp(-Dt * (bAimed ? 9.0f : 4.0f)));
	if (!bOldFeet)
	{
		// bodies and shields kept apart: shield to shield, two men stand some 75 cm pelvis to pelvis (the contact solve
		// keeps what is left out of each other)
		// (a blow that lands: his guard is beaten aside and the striker steps in to arm's length)
		const bool bIn = (B.Phase == EPhase::Attack || B.Phase == EPhase::Close) && B.bWillHit;
		B.Gap = FMath::Max(B.Gap, B.Phase == EPhase::Over ? 78.0f : bIn ? 50.0f : 72.0f);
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
	// on their way to their place: from the moment the pair turn to go until the planned middle is there
	const bool bOnWay = !bOldFeet && B.Phase == EPhase::Approach && B.bGone;
	const bool bTurningIn = bOnWay && B.Arc >= 0.0f;
	for (FFigure* F : Fig)
	{
		F->MaxSpeed = Speed;
		F->Travel = bOnWay ? B.ApproachSpeed : 0.0f;
		F->Settle = bTurningIn ? Smooth(B.Arc / UE_HALF_PI) : 0.0f;
	}
	if (B.Phase == EPhase::Approach && !bOldFeet && !bOnWay)
	{
		// still in the line, the weapons coming down: facing the box until they turn to go
	}
	else if (bTurningIn)
	{
		// through the turn each man's body turns round to the other at the turn's own rate, a little ahead of his
		// feet (which still carry him forward as he brakes), so that he is facing him by the time he stops
		const FVector2D Across(FMath::Cos(B.Orbit), FMath::Sin(B.Orbit));
		for (int32 i = 0; i < 2; ++i)
		{
			const FVector2D Way = (B.ArcDir * FMath::Cos(B.Arc) + Across * ((i == 0 ? 1.0f : -1.0f) * FMath::Sin(B.Arc))).GetSafeNormal();
			Fig[i]->GoalYaw = Way.IsNearlyZero() ? Fig[i]->GoalYaw : FMath::RadiansToDegrees(FMath::Atan2(Way.Y, Way.X));
		}
	}
	else if (B.Phase != EPhase::Appeal)
	{
		// facing the way they go until they turn in (the pair's way as they turn to set off, each man's own once he
		// moves: they open out as they go), then each other
		const bool bWalking = B.Phase == EPhase::Approach && (!bOldFeet || FVector2D::Distance(B.Home, B.Mid) > 150.0f);
		const float Heading = YawTo(B.Mid, B.Home);
		for (int32 i = 0; i < 2; ++i)
		{
			FFigure& F = *Fig[i];
			const float Own = bOldFeet ? 0.0f : FMath::Clamp((float(F.Vel.Size()) - 60.0f) / 100.0f, 0.0f, 1.0f);
			const FVector2D Way = (F.Vel.GetSafeNormal() * Own + Flat(Fwd(Heading)) * (1.0f - Own)).GetSafeNormal();
			F.GoalYaw = !bWalking ? YawTo(F.Pos, Fig[1 - i]->Pos) : Way.IsNearlyZero() ? Heading : FMath::RadiansToDegrees(FMath::Atan2(Way.Y, Way.X));
		}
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
	// a blow caught on the shield knocks the board back at once; it is brought back up more slowly
	F.Jolt.Step(Dt, F.Jolt.Target > 0.0f ? 0.035f : 0.16f);
	if (F.Jolt.Target > 0.0f && F.Jolt.Value > 0.85f * F.Jolt.Target)
	{
		F.Jolt.Target = 0.0f;
	}
	F.Hurt = FMath::Max(0.0f, F.Hurt - Dt / 1.5f);
	StepSalute(F, Dt);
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
		if (!bOldFeet)
		{
			// at attention: the legs all but straight (the pelvis is asked higher than they reach, so MoveBody holds
			// it by the legs' length and the knees keep one bend), the weight over the arches rather than the toes
			P.PelvisZ = 97.0f; P.Lean = 2.0f; P.Lunge = -6.0f; P.Side = 0.0f;
		}
		FPose Attention = P;
		// raised: the chest up and the head up to the box, the weapon thrust up and a little forward at it, the other
		// arm braced (the shield held in to the body); past 1 (the raise's overshoot) and in the pump, further
		const float Raw = F.Salute.Value;
		const float Over = FMath::Clamp((Raw - 1.0f) / 0.12f, -0.5f, 1.0f);
		const float Pump = bSaluteRaised && Raw > 0.8f ? PumpOf(F) : 0.0f;
		const float Snap = Pump > 0.0f ? FMath::Max(Over, Pump) : Over;
		P.Lean -= 4.0f + 2.0f * Snap; P.Head -= 5.0f + 3.0f * Snap; P.PelvisZ += 1.0f;
		// held up, never quite still: the weight eased from foot to foot, each man in his own time, and driven
		// forward into each thrust
		P.Aside = FMath::Lerp(1.0f, 2.4f, Hash01(F.Seed * 47.0f)) * FMath::Sin(UE_TWO_PI * (0.28f + 0.14f * Hash01(F.Seed * 41.0f)) * Clock + UE_TWO_PI * Hash01(F.Seed * 73.0f));
		P.Head += 1.8f * FMath::Sin(UE_TWO_PI * (0.2f + 0.15f * Hash01(F.Seed * 79.0f)) * Clock + UE_TWO_PI * Hash01(F.Seed * 83.0f));
		P.Lunge += 3.0f * Pump;
		if (F.Kind == EKind::Retiarius)
		{
			P.R = FVector(14, -26, 92); P.L = FVector(FMath::Lerp(24.0f, 36.0f, Hash01(F.Seed * 59.0f)), 22, FMath::Lerp(188.0f, 202.0f, Hash01(F.Seed * 53.0f)))
				+ FVector(8, 0, 3) * Snap;
			P.Blade = FVector(FMath::Lerp(0.05f, 0.35f, Hash01(F.Seed * 43.0f)) + 0.2f * Snap, 0, 1);   // the trident raised
			Attention.R = FVector(10, -28, 85); Attention.L = FVector(20, 22, 100); Attention.Blade = FVector(0.1, 0, 1);
		}
		else
		{
			// (how high and how far forward he holds it, and its angle, his own: most at 190 to 200 cm, one or two lower)
			const float Hi = Hash01(F.Seed * 53.0f), Fw = Hash01(F.Seed * 59.0f);
			P.R = FVector(FMath::Lerp(16.0f, 30.0f, Fw), -24, Hi < 0.2f ? FMath::Lerp(176.0f, 186.0f, Hi / 0.2f) : FMath::Lerp(190.0f, 200.0f, Hi))
				+ FVector(8, 0, 3) * Snap;
			P.Blade = FVector(FMath::Lerp(0.15f, 0.6f, Hash01(F.Seed * 43.0f)) + 0.25f * Snap, 0, 1);
			P.L = FVector(22, 17, 100);
			Attention.R = FVector(10, -24, 88); Attention.Blade = FVector(0.6, 0, -0.8);
			if (F.Kind == EKind::Hoplomachus && !bOldFeet)
			{
				// the spear is stood upright at his side at attention (a sword's point goes down, but a spear lowered
				// from the salute would swing through the men beside him)
				Attention.R = FVector(8, -26, 108); Attention.Blade = FVector(0.05, 0, 1);
			}
		}
		const float S = FMath::Clamp(F.Salute.Value, 0.0f, 1.0f);
		FPose Stand = Attention.Lerp(P, Smooth((S - 0.25f) / 0.75f));
		if (!bOldFeet)
		{
			// all that moves in the line: a slow breath in the chest and arms (the pelvis and legs take no part)
			const float In = FMath::Sin(UE_TWO_PI * (Clock / 4.3f + F.Seed * 3.0f));
			Stand.R.Z += 0.5f * In; Stand.L.Z += 0.5f * In; Stand.Lean -= 0.3f * In; Stand.Head += 0.4f * In;
		}
		T = T.Lerp(Stand, FMath::Min(1.0f, S * 4.0f));
	}
	// ad digitum: down on the right knee, the weapon pointing at the ground, the left hand raised with one finger
	if (F.Appeal.Value > 0.01f)
	{
		FPose P = T;
		P.Kneel = 1.0f; P.PelvisZ = 52.0f; P.Lean = 6.0f; P.LeftFwd = 10.0f; P.Head = -12.0f; P.Lunge = 0.0f; P.Front = 10.0f; P.Rear = -25.0f;
		P.R = FVector(30, -28, 45); P.Blade = FVector(0.3, 0, -1);
		P.L = FVector(14, 22, 168);
		// (where he got up to his knee, when he was brought down: the fall leaves him well behind his stance, or aside)
		P.Lunge += F.DownOff.X; P.Front += F.DownOff.X; P.Rear += F.DownOff.X; P.R.X += F.DownOff.X; P.L.X += F.DownOff.X;
		P.Lat = F.DownOff.Y; P.Aside = 0.0f; P.Toe = 0.0f;
		T = T.Lerp(P, FMath::Clamp(F.Appeal.Value, 0.0f, 1.0f));
	}
	// the winner's part in a defeat (Wound): a push kick of the rear foot into the other's board, or a barge with the
	// right shoulder behind the blow (the thrust's own follow-through) into it; on top of whatever he is playing
	if (F.KickClock >= 0.0f)
	{
		F.KickClock += Dt;
		const float K = F.KickClock;
		// (chambered from 0.08 s, the sole on the board from 0.34, driving it back from 0.40 and following it to 0.52,
		// down again by 0.85)
		const float Out = K < 0.34f ? Smooth((K - 0.08f) / 0.26f) : K < 0.52f ? 1.0f : 1.0f - Smooth((K - 0.52f) / 0.33f);
		const float Lean = K < 0.40f ? Smooth((K - 0.05f) / 0.30f) : 1.0f - Smooth((K - 0.45f) / 0.40f);
		T.Kick = FMath::Max(T.Kick, Out);
		// (the hips driven in a little behind the sole, the trunk leaning back against it)
		T.Lean -= 12.0f * Lean; T.PelvisZ += 3.0f * Lean; T.Lunge += 12.0f * Lean; T.Rear += 8.0f * Lean;
		// (his own board lifted and drawn aside to the left, out of the leg's way)
		T.R.X -= 18.0f * Lean; T.R.Z += 6.0f * Lean; T.L.X -= 6.0f * Lean; T.L.Y += 22.0f * Lean; T.L.Z += 24.0f * Lean; T.Head -= 6.0f * Lean;
		if (K > 0.95f)
		{
			F.KickClock = -1.0f;
		}
	}
	if (F.BargeClock >= 0.0f)
	{
		F.BargeClock += Dt;
		const float K = F.BargeClock;
		// (in at 0.30 s, the right shoulder leading; back to his guard by 0.9)
		const float In = K < 0.30f ? Smooth(K / 0.30f) : 1.0f - Smooth((K - 0.40f) / 0.50f);
		T.Lunge += 30.0f * In; T.Front += 30.0f * In; T.Rear += 22.0f * In; T.LeftFwd -= 55.0f * In; T.Lean += 10.0f * In;
		T.R = FMath::Lerp(T.R, FVector(-12, -30, 112), In); T.L.X += 10.0f * In; T.L.Y -= 6.0f * In; T.PelvisZ -= 4.0f * In;
		if (K > 0.95f)
		{
			F.BargeClock = -1.0f;
		}
	}
	// his weapon struck from his hand: in its flight, then lying; as he gets up (the rise, or the rise to a knee) his
	// right hand goes down to it from 0.55 s and takes it at 0.98 s, at the rise's reach to it (DefeatMove 2 and 3,
	// 0.95 s; the heavy types a quarter slower). Taken later, at 1.12 s, the hand had already risen from it with the
	// rise and the weapon jumped 30 cm up into it
	if (F.bWeaponOff)
	{
		F.FlyTime += Dt;
		const float Slow = IsHeavy(F.Kind) ? 1.25f : F.Kind == EKind::Retiarius ? 0.85f : 1.0f;
		const bool bRising = F.Balance == EBalance::Rising && F.Defeat >= 0 && F.Action && (F.Action == &DefeatMove(F, 2) || F.Action == &DefeatMove(F, 3));
		FQuat Q;
		FVector Grip;
		F.FlyAt(F.FlyTime, Grip, Q);
		F.PickAt = Grip + Up * 2.0f;
		F.PickW.Target = bRising && F.ActionClock > 0.55f * Slow ? 1.0f : 0.0f;
		const bool bLate = F.Balance == EBalance::Steady && F.FlyTime > 1.5f;
		if ((bRising && F.ActionClock > 0.98f * Slow && F.PickW.Value > 0.85f) || bLate)
		{
			// taken up: the blade as it lay, turned from there by the pose (its eased direction, in the stance's frame)
			F.bWeaponOff = false;
			F.PickW.Target = 0.0f;
			const FVector X = Q.GetAxisX(), Fw = Fwd(F.Yaw), Rt = RightOf(F.Yaw);
			const FVector Local(X | Fw, -(X | Rt), X.Z);
			F.Blade.Set(Local);
			F.Shown.Blade = Local;
			UE_LOG(LogTemp, Display, TEXT("Colosseum: t=%.3f fig %d takes up his weapon%s"), Clock, int32(&F - Figures.GetData()), bLate ? TEXT(" (standing, late)") : TEXT(""));
		}
	}
	F.PickW.Step(Dt, 0.10f);
	if (F.Defeat < 0 && F.Appeal.Target < 0.5f && F.Appeal.Value < 0.02f)
	{
		F.DownOff = FVector2D::ZeroVector;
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
		// (in the line it is off from attention on, not only with the weapon raised; and off on the way to a place)
		const float LiveWant = (F.Balance == EBalance::Steady ? 1.0f : 0.0f) * FMath::Clamp(1.0f - FMath::Max(4.0f * F.Salute.Value, 1.5f * F.Appeal.Value), 0.0f, 1.0f)
			* (1.0f - 0.7f * FMath::Clamp(F.Rest.Value, 0.0f, 1.0f)) * (F.bGait ? 0.35f : 1.0f) * (1.0f - FMath::Clamp(T.Kneel, 0.0f, 1.0f))
			* (1.0f - FMath::Clamp(F.Carry.Value, 0.0f, 1.0f));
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
		// (in the line: a slight, slow shift of the weight from side to side, each man in his own time)
		F.Sway.Target = (-0.3f * F.Stance.Wide * Sh + 2.5f * Wave(0.23f, 0.4f)) * K * Busy
			+ 0.7f * FMath::Clamp(4.0f * F.Salute.Value, 0.0f, 1.0f) * Wave(0.09f + 0.03f * Hash01(F.Seed * 31.0f), 0.0f);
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
	float HipWant = 0.5f * (T.LeftFwd + HipAhead) - 1.5f * Twist;
	// on his way to a place: upright, the trunk leaning a little into the run and facing the way he goes, the head
	// up; the weapon arm bent and swinging against the legs, the shield carried before the left side; shoulders and
	// hips turning against each other with the stride. Over the guard, eased in as he sets off and out as he stops.
	// (Through the turn that ends his way it gives way to the guard, two thirds of the way; the rest goes as his
	// last steps set his feet.)
	F.Carry.Target = bOldFeet || F.Balance != EBalance::Steady ? 0.0f : F.Travel > 0.0f ? 1.0f - 0.65f * F.Settle : F.bStride ? 0.35f : 0.0f;
	F.Carry.Step(Dt, 0.2f);
	if (F.Carry.Value > 0.01f)
	{
		const float Jog = F.StrideJog;
		const float V = float(F.Vel.Size());
		const float Go = FMath::Clamp(V / 150.0f, 0.0f, 1.0f);       // standing and turning: no swing
		const float Sw = F.StrideSwing * Go;
		const float Bob = F.BodyZ.Value;                            // the arms ride on the trunk
		FPose P = T;
		P.PelvisZ = FMath::Lerp(90.9f, 88.5f, Jog);
		P.Lunge = 0.0f; P.Front = P.Rear = 0.0f; P.Side = 0.0f; P.Tilt = -3.0f; P.Kneel = 0.0f;
		P.Lean = FMath::Lerp(2.0f + 0.015f * V, 3.5f + 0.02f * V, Jog);
		P.LeftFwd = -FMath::Lerp(4.0f, 7.0f, Jog) * Sw;
		P.Head = -0.4f * P.Lean;
		const float Lift = P.PelvisZ - F.Base.PelvisZ;              // the guard's hands, carried up with the trunk
		switch (F.Kind)
		{
		case EKind::Retiarius:
			// the net hand as in his guard, a little higher, swinging. With the net he carries the trident upright at
			// his left side, clear of his own shoulder and legs (held as in the guard, prongs down and forward, its
			// shaft would run through his upper arm as he jogs); without it, in both hands as in his guard.
			P.R = F.Base.R + FVector(8.0f * Sw, 0.0f, Lift * 0.6f + Bob);
			if (F.bHasNet)
			{
				P.L = FVector(10.0f - 3.0f * Sw, 27.0f, 106.0f + Bob);
				P.Blade = FVector(0.15, 0.0, 0.99);
			}
			else
			{
				P.L = F.Base.L + FVector(-4.0f * Sw, 4.0f, Lift * 0.6f + Bob);
			}
			break;
		case EKind::Hoplomachus:
		{
			// the spear: upright on the right shoulder, sloped a little back, while he turns to go (so it does not
			// sweep across his front or the men beside him); lowered to the slope, held at the hip with its point up
			// and forward, only once he faces his way and is moving, and kept there until he has stopped; the
			// small shield at the left side
			if (FMath::Abs(FMath::FindDeltaAngleDegrees(F.Yaw, F.GoalYaw)) < 20.0f && V > 80.0f)
			{
				F.SpearLow.Target = 1.0f;
			}
			F.SpearLow.Step(Dt, 0.25f);
			const float Low = Smooth(F.SpearLow.Value);
			P.R = FMath::Lerp(FVector(6.0f, -24.0f, 112.0f + Bob), FVector(10.0f + 6.0f * Sw, -24.0f, 97.0f + Bob), Low);
			P.Blade = FMath::Lerp(FVector(-0.2, 0.0, 0.98), FVector(0.8, 0.0, 0.6), Low);
			P.L = FVector(FMath::Lerp(18.0f, 24.0f, Jog) - 7.0f * Sw, 24.0f, FMath::Lerp(102.0f, 110.0f, Jog) - 3.0f * Sw + Bob);
			break;
		}
		default:
		{
			// the sword arm: hanging and swinging in a walk, the point down and forward; bent to a right angle in a
			// jog, the point up and forward
			const FVector WalkR(12.0f + 10.0f * Sw, -25.0f, 92.0f + 3.0f * FMath::Abs(Sw) + Bob);
			const FVector JogR(20.0f + 14.0f * Sw, -26.0f, 102.0f + 5.0f * Sw + Bob);
			P.R = FMath::Lerp(WalkR, JogR, Jog);
			P.Blade = FMath::Lerp(FVector(0.75, 0.0, -0.65), FVector(0.6 + 0.15 * Sw, 0.0, 0.8), Jog);
			if (F.Kind == EKind::Thraex)
			{
				P.L = FVector(FMath::Lerp(18.0f, 24.0f, Jog) - 7.0f * Sw, 24.0f, FMath::Lerp(102.0f, 110.0f, Jog) - 3.0f * Sw + Bob);
			}
			else
			{
				// the tall shield: before the left side, nearly still, far enough forward and to the left that
				// neither knee comes up through its board in a jog: the left knee rises to about 5 cm from it (4 cm
				// nearer the body it clears a flat board by under 1 cm, and the board is curved)
				P.L = FVector(FMath::Lerp(33.0f, 43.0f, Jog) - 2.5f * Sw, FMath::Lerp(22.0f, 24.0f, Jog), FMath::Lerp(102.0f, 108.0f, Jog) + Bob);
			}
			break;
		}
		}
		const float C = Smooth(F.Carry.Value);
		T = T.Lerp(P, C);
		HipWant = FMath::Lerp(HipWant, FMath::Lerp(4.0f, 6.0f, Jog) * Sw, C);
	}
	else
	{
		F.SpearLow.Set(0.0f);
	}
	F.Target = T;
	F.HipTurn.Target = HipWant;

	// the springs: the hands quickest, the trunk slower, the head slowest, so the body follows through
	F.PelvisZ.Target = T.PelvisZ; F.Lunge.Target = T.Lunge; F.Front.Target = T.Front; F.Rear.Target = T.Rear; F.Lean.Target = T.Lean;
	F.LeftFwd.Target = T.LeftFwd; F.Head.Target = T.Head; F.Kneel.Target = T.Kneel; F.Tilt.Target = T.Tilt; F.Net.Target = T.Net; F.Side.Target = T.Side;
	F.Lat.Target = T.Lat; F.Aside.Target = T.Aside; F.Toe.Target = T.Toe; F.Kick.Target = T.Kick;
	F.R.Aim(T.R); F.L.Aim(T.L); F.Blade.Aim(T.Blade);
	F.PelvisZ.Step(Dt, 0.09f); F.Lunge.Step(Dt, 0.08f); F.Lean.Step(Dt, 0.10f); F.LeftFwd.Step(Dt, 0.09f); F.Kneel.Step(Dt, 0.15f);
	F.Front.Step(Dt, 0.05f); F.Rear.Step(Dt, 0.05f); F.Head.Step(Dt, 0.14f); F.Tilt.Step(Dt, 0.07f); F.Net.Step(Dt, 0.05f); F.Side.Step(Dt, 0.10f);
	F.Lat.Step(Dt, 0.06f); F.Aside.Step(Dt, 0.06f); F.Toe.Step(Dt, 0.06f); F.Kick.Step(Dt, 0.03f);
	F.R.Step(Dt, 0.045f); F.L.Step(Dt, 0.065f); F.Blade.Step(Dt, 0.05f);
	FPose& S = F.Shown;
	S.PelvisZ = F.PelvisZ.Value; S.Lunge = F.Lunge.Value; S.Front = F.Front.Value; S.Rear = F.Rear.Value; S.Lean = F.Lean.Value;
	S.LeftFwd = F.LeftFwd.Value; S.Head = F.Head.Value; S.Kneel = FMath::Clamp(F.Kneel.Value, 0.0f, 1.0f); S.Tilt = F.Tilt.Value; S.Net = F.Net.Value; S.Side = F.Side.Value;
	S.Lat = F.Lat.Value; S.Aside = F.Aside.Value; S.Toe = F.Toe.Value; S.Kick = FMath::Clamp(F.Kick.Value, 0.0f, 1.0f);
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
	const bool bOnWay = !bOldFeet && F.Travel > 0.0f && F.Balance == EBalance::Steady;
	float Top = F.MaxSpeed;
	if (bOnWay && To.Size() > 150.0f)
	{
		// setting off: he turns to face his way first, stepping round on the spot, and goes no faster than he faces it
		// (near his place he may turn as he stops)
		Top *= FMath::Clamp((FMath::Cos(FMath::DegreesToRadians(FMath::FindDeltaAngleDegrees(F.Yaw, YawTo(F.Pos, F.Goal)))) - 0.3f) / 0.5f, 0.0f, 1.0f);
	}
	if (Want.Size() > Top)
	{
		Want = Want.GetSafeNormal() * Top;
	}
	if (bOnWay)
	{
		// and round a man in his way (the pairs' ways cross near the line, and two men's ways back to their places
		// in it): pushed off to the side he is already on, more the nearer, from 1.7 m
		for (const FFigure& O : Figures)
		{
			if (&O == &F)
			{
				continue;
			}
			const FVector2D Off = F.Pos - O.Pos;
			const float Dist = float(Off.Size());
			if (Dist < 170.0f && Dist > 1.0f)
			{
				Want += Off / Dist * (150.0f * Smooth((170.0f - Dist) / 90.0f));
			}
		}
	}
	const float Was = float(F.Vel.Size());
	F.Vel += (Want - F.Vel) * (1.0f - FMath::Exp(-Dt * 8.0f));
	if (bOnWay && F.Vel.Size() > Was + 300.0f * Dt)
	{
		F.Vel = F.Vel.GetSafeNormal() * (Was + 300.0f * Dt);       // he picks up speed over a second, not in a step
	}
	F.Pos += F.Vel * Dt;
	if (!bOldFeet && F.bFeetKnown && F.Balance == EBalance::Steady)
	{
		// held to the body: where he is drawn (the pelvis over his feet) is where he is, so a pair whose feet fall
		// behind their planned places do not leave their bodies behind (a lunge leads the pelvis, not the stance)
		const FVector2D Under = F.Body - Flat(Fwd(F.Yaw)) * F.Shown.Lunge + Flat(RightOf(F.Yaw)) * (F.Shown.Lat + F.Shown.Aside);
		const FVector2D Off = F.Pos - Under;
		const float Leash = 40.0f + 0.1f * float(F.Vel.Size());
		if (Off.Size() > Leash)
		{
			F.Pos = Under + Off.GetSafeNormal() * Leash;
		}
	}
	const float Delta = FMath::FindDeltaAngleDegrees(F.Yaw, F.GoalYaw);
	// degrees a second: in the stance, as fast as the feet can pivot; a man setting off turns about in two steps
	const float TurnRate = F.bStride ? 220.0f : (bOldFeet || F.bGait) ? 300.0f : 240.0f;
	if (bOldFeet || Dt <= 0.0f)
	{
		F.Yaw = FRotator::NormalizeAxis(F.Yaw + FMath::Clamp(Delta * (1.0f - FMath::Exp(-Dt * 9.0f)), -TurnRate * Dt, TurnRate * Dt));
	}
	else
	{
		// the rate he would turn at, reached no faster than 700 degrees a second squared: a turn starts and ends
		// eased (the arrival's quarter turn to face the opponent no longer snaps round); within a few degrees the rate
		// may change at once, so small corrections in the fight are not slowed
		const float WantRate = FMath::Clamp(Delta * (1.0f - FMath::Exp(-Dt * 9.0f)) / Dt, -TurnRate, TurnRate);
		const float Acc = FMath::Abs(Delta) < 6.0f ? 1e5f : 700.0f;
		F.YawVel += FMath::Clamp(WantRate - F.YawVel, -Acc * Dt, Acc * Dt);
		F.Yaw = FRotator::NormalizeAxis(F.Yaw + F.YawVel * Dt);
	}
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
	/**
	 * A stride's timing by speed, for a man on his way to a place (StepStride): the step period (one foot's landing to
	 * the other's) and how long each foot stays on the ground.
	 * A walk (Jog 0): 110 steps a minute at 1 m/s, 120 at 1.5; each foot down for 60% of its cycle, so both are down
	 * for a fifth of every step (reference/footwork.md, 3).
	 * A jog (Jog 1): 171 steps a minute at 2.6 m/s, 177 at 3.2; the foot down for 0.29 s at 2.6 m/s and 0.26 s at 3.2,
	 * so there is a flight of 0.06 to 0.08 s in every step (a sixth to a quarter of it: a light jog, not a bounding
	 * run); setting off and stopping (under 1 m/s) the contact is longer than the step and both feet are down
	 * between steps, as in a walk.
	 * Each man's steps are up to 3% longer or shorter in time than that (Seed: his own), so two men side by side do
	 * not keep step.
	 */
	void StrideTiming(float Speed, float Jog, float Seed, float& Period, float& Contact)
	{
		const float V = FMath::Min(Speed / 100.0f, 4.0f);
		const float WalkT = FMath::Min(60.0f / (90.0f + 20.0f * V), 0.6f);
		const float JogT = 0.40f - 0.019f * V;
		const float Own = 1.0f + 0.06f * (Hash01(Seed * 53.0f + 0.37f) - 0.5f);
		Period = Own * FMath::Lerp(WalkT, JogT, Jog);
		Contact = Own * FMath::Lerp(1.2f * WalkT, FMath::Clamp(0.42f - 0.052f * V, 0.18f, 1.1f * JogT), Jog);
	}
	/** The leg's reach (hip to ankle, of 87 cm) a planted foot may ask of the pelvis: in the fighting crouch, standing in the line, and in a stride. */
	constexpr float CrouchReach = 0.975f * 87.0f;
	constexpr float StandReach = 0.994f * 87.0f;
	constexpr float StrideReach = 0.995f * 87.0f;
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
	// (going over in a defeat the feet stay where the stagger left them: he pivots on his heels, PLAN.md "Varied
	// gladiator defeats")
	const bool bLocked = F.Balance == EBalance::Down || (F.Balance == EBalance::Rising && F.BalanceTime < 0.6f)
		|| (F.Balance == EBalance::Falling && F.Defeat >= 0 && F.BalanceTime > 0.15f);
	float GaitPeriod, GaitSwing, GaitOverlap, RunK;
	GaitTiming(Speed, GaitPeriod, GaitSwing, GaitOverlap, RunK);
	// a walk or a run (to their place, a rush, a flight): the feet pass each other; otherwise the fighting stance
	F.bGait = Speed > St.GaitSpeed * (F.bGait ? 0.75f : 1.0f);
	const bool bGait = F.bGait;
	// in the line the feet are side by side from attention on (so nobody steps as the weapons go up); in a pause half so
	const float Stand = FMath::Clamp(F.Salute.Value * 4.0f, 0.0f, 1.0f);
	const float Square = FMath::Clamp(FMath::Max(Stand, F.Rest.Value * 0.5f), 0.0f, 1.0f);

	// where the balls of the feet belong: the lead (left) ahead and to the left, the rear behind and out, both a
	// little ahead of the moving body; the toes turned as the stance has them
	FVector2D Home[2];
	float HomeYaw[2];
	{
		const float Long = bGait ? 0.0f : FMath::Lerp(St.Long, 6.0f, Square);
		const float Wide = bGait ? 18.0f : FMath::Lerp(St.Wide, 24.0f, Square);
		// in a run the feet are placed from the pelvis itself, which leads the stance middle by a few centimetres
		const FVector2D Root = (bGait ? FMath::Lerp(F.Pos, F.Body, RunK) : F.Pos) + F.Vel * (bGait ? 0.0f : 0.12f) + F.PushVel * (F.Defeat >= 0 ? 0.0f : 0.3f) - Rt2 * P.Lat;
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
		F.bStride = false;
	}

	// on his way to a place the feet keep the stride's own cycle (StepStride). It begins from standing feet (a
	// step not yet off the ground is dropped), with the foot on the side he turns to, and ends when he is off his
	// way, slow, and both feet are down; a shove ends it at once.
	if (F.bStride && F.Balance != EBalance::Steady)
	{
		F.bStride = false;
	}
	if (!F.bStride && F.Travel > 0.0f && F.Balance == EBalance::Steady && !bLocked && !F.bTurnStep
		&& (!F.Feet[0].Swinging() || F.Feet[0].U <= 0.0f) && (!F.Feet[1].Swinging() || F.Feet[1].U <= 0.0f))
	{
		F.bStride = true;
		F.StrideEnd = 0.0f;
		F.StrideJog = F.Travel >= 220.0f ? 1.0f : 0.0f;
		for (FFoot& Ft : F.Feet)
		{
			Ft.U = 1.0f;
			Ft.Lift = 0.0f;
		}
		F.Pending = -1;
		float Period, Contact;
		StrideTiming(Speed, F.StrideJog, F.Seed, Period, Contact);
		const int32 First = FMath::FindDeltaAngleDegrees(F.Yaw, F.GoalYaw) >= 0.0f ? 1 : 0;
		// that foot is at the end of its stance; the second man of a pair an eighth of a second behind the first
		const float Late = int32(&F - Figures.GetData()) % 2 ? 0.12f / (2.0f * Period) : 0.0f;
		F.StridePhase = FMath::Clamp(Contact / (2.0f * Period), 0.3f, 0.7f) + 0.5f * First - Late;
	}
	if (F.bStride)
	{
		F.bGait = true;
		StepStride(F, Dt);
		if (F.bStride)
		{
			return;
		}
		F.bGait = false;
	}

	// the feet in the air: along a minimum-jerk path, a quick lift and a low glide in, the heel and toe rolling
	for (int32 s = 0; s < 2; ++s)
	{
		FFoot& Ft = F.Feet[s];
		// (in the line the heels are down)
		Ft.Rest = (s == 0 ? St.FrontHeel : St.RearHeel) * (1.0f - P.Kneel) * (1.0f - Stand);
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
	// the stagger of a defeat, and the rise from it: quick, low steps straight to where its pose has the feet (back,
	// aside, or in under him), one foot at a time, the one further off first, so the feet are under him
	if (F.Defeat >= 0 && (bReact || F.Balance == EBalance::Rising))
	{
		if (!F.Feet[0].Swinging() && !F.Feet[1].Swinging())
		{
			const int32 s = E[0] >= E[1] ? 0 : 1;
			if (E[s] > 4.0f)
			{
				FFoot& Ft = F.Feet[s];
				Ft.From = Ft.Pos;
				Ft.To = Home[s];
				Ft.FromYaw = Ft.Yaw;
				Ft.ToYaw = HomeYaw[s];
				const float Len = float(FVector2D::Distance(Ft.From, Ft.To));
				Ft.Kind = Len < 6.0f ? EStep::Adjust : EStep::Lateral;
				Ft.Dur = FMath::Clamp(0.10f + Len / 400.0f, 0.10f, 0.22f);
				Ft.Arc = FMath::Clamp(Len / 6.0f, 2.0f, 7.0f);
				Ft.U = 0.0f;
			}
		}
		F.Pending = -1;
		F.Quiet = 0.0f;
		return;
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
	// a small settling step (not in the line: there a man in his place keeps his feet where they are)
	const bool bAdjust = F.Quiet > F.NextAdjust && FMath::Max(E[0], E[1]) > 2.5f && Stand < 0.5f;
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

void AColosseumArena::StepStride(FFigure& F, float Dt) const
{
	// The feet of a man on his way to a place: a cycle with a cadence of its own (StrideTiming), the left foot
	// landing at whole phases and the right at halves. A foot on the ground stays where it landed (it cannot slide);
	// it leaves when its share of the cycle is over, swings through on a minimum-jerk path (at rest on the ground at
	// both ends) and lands, on the beat, ahead of where the pelvis will then be, so that the pelvis passes over it
	// in the middle of its stance. In a jog the stance is shorter than the step, which leaves both feet in the air
	// between steps; in a walk it is longer and both are down. Standing and turning (before he sets off) the same
	// cycle steps him round on the spot.
	const float Speed = float(F.Vel.Size());
	const float Jog = F.StrideJog;
	float Period, Contact;
	StrideTiming(Speed, Jog, F.Seed, Period, Contact);
	const float StanceFrac = FMath::Clamp(Contact / (2.0f * Period), 0.3f, 0.7f);
	const float Moving = FMath::Clamp((Speed - 15.0f) / 60.0f, 0.0f, 1.0f);
	const FVector2D VelDir = F.Vel.GetSafeNormal();
	auto WayAt = [&](float Yaw) { const FVector2D D = (Flat(Fwd(Yaw)) * (1.0f - Moving) + VelDir * Moving).GetSafeNormal(); return D.IsNearlyZero() ? Flat(Fwd(Yaw)) : D; };
	const FVector2D Dir = WayAt(F.Yaw);
	// the pelvis as it is drawn (MoveBody carries it on after this), which the feet are placed under
	const FVector2D PelvisNow = F.Body + F.Vel * Dt;
	// At his place (off his way, and slow) the last steps bring him round to face where he should and set his feet
	// where he is to stand: in his guard before the other man, or side by side in the line. So the fighting steps
	// that take over find the stance already made, and he sinks into his guard without a long step back.
	const bool bArrived = F.Travel <= 0.0f && Speed < 90.0f;
	F.StrideEnd = bArrived ? F.StrideEnd + Dt : 0.0f;
	FVector2D EndAt[2];
	float EndYaw[2];
	{
		const FStance& St = F.Stance;
		const float Stand = FMath::Clamp(F.Salute.Value * 4.0f, 0.0f, 1.0f);
		const FVector2D FwG = Flat(Fwd(F.GoalYaw)), RtG = Flat(RightOf(F.GoalYaw));
		const float Long = FMath::Lerp(St.Long, 6.0f, Stand), Wide = FMath::Lerp(St.Wide, 24.0f, Stand);
		EndAt[0] = F.Pos + FwG * (0.5f * Long) - RtG * (0.5f * Wide);
		EndAt[1] = F.Pos - FwG * (0.5f * Long) + RtG * (0.5f * Wide);
		EndYaw[0] = F.GoalYaw + FMath::Lerp(St.FrontYaw, 0.0f, Stand);
		EndYaw[1] = F.GoalYaw + FMath::Lerp(St.RearYaw, 8.0f, Stand);
	}
	bool bPlaced = FMath::Abs(FMath::FindDeltaAngleDegrees(F.Yaw, F.GoalYaw)) < 25.0f;
	for (int32 s = 0; s < 2; ++s)
	{
		bPlaced &= FVector2D::Distance(F.Feet[s].Pos, EndAt[s]) < 14.0f && FMath::Abs(FMath::FindDeltaAngleDegrees(F.Feet[s].Yaw, EndYaw[s])) < 30.0f;
	}
	// he stops once his feet are there (or after two seconds of it, or when a fighting move has begun): the foot in
	// the air comes down, the other stays
	const bool bStopping = F.Travel <= 0.0f && ((bArrived && (bPlaced || F.StrideEnd > 2.0f)) || F.Action != nullptr);
	// where a foot leaving the ground now, with Rem seconds to its landing, is to land, and how turned: ahead of
	// where the pelvis will be by a little under half the ground it will cover in the stance, and to its own side
	// of his line (a jog's feet land nearer the line than a walk's); at his place, where he is to stand. (A landing
	// is made on the first tick after its beat, half a tick late on average: the aim allows for that.)
	auto Aim = [&](int32 s, float Rem, FVector2D& OutTo, float& OutYaw)
	{
		if (bArrived)
		{
			OutTo = EndAt[s] + F.Vel * Rem;
			OutYaw = EndYaw[s];
			return;
		}
		const float YawAt = F.Yaw + FMath::Clamp(FMath::FindDeltaAngleDegrees(F.Yaw, F.GoalYaw), -220.0f * Rem, 220.0f * Rem);
		const FVector2D DirAt = WayAt(YawAt);
		const FVector2D RightAt(-DirAt.Y, DirAt.X);
		const float Ahead = (0.5f - 0.05f * Jog) * Speed * Contact + FMath::Lerp(4.0f, 2.0f, Jog);
		const float Out = FMath::Lerp(11.0f, FMath::Lerp(8.0f, 5.5f, Jog), FMath::Clamp(Speed / 150.0f, 0.0f, 1.0f));
		OutTo = PelvisNow + F.Vel * (Rem + 0.5f * Dt) + DirAt * Ahead + RightAt * (s == 0 ? -Out : Out);
		// (the foot is set down turned as his body will be: along his way on the straight, round with him in a turn)
		OutYaw = YawAt + (s == 0 ? -4.0f : 4.0f);
	};
	const float Before = F.StridePhase;
	F.StridePhase += Dt / (2.0f * Period);
	if (F.StridePhase > 64.0f)
	{
		F.StridePhase -= 64.0f;
	}
	F.StrideSwing = FMath::Cos(UE_TWO_PI * F.StridePhase);
	const float LandPitch = FMath::Lerp(-12.0f, -4.0f, Jog) * Moving;      // a walk lands on the heel, a jog nearly flat
	// where the ball leaves the ground behind the pelvis, and how far the heel has risen by then
	const float OffAt = FMath::Max((0.5f + 0.05f * Jog) * Speed * Contact - FMath::Lerp(4.0f, 2.0f, Jog), 14.0f);
	const float OffPitch = FMath::Lerp(36.0f, 55.0f, Jog) * FMath::Clamp(Speed / 120.0f, 0.25f, 1.0f);
	for (int32 s = 0; s < 2; ++s)
	{
		FFoot& Ft = F.Feet[s];
		const float Psi0 = FMath::Frac(Before - 0.5f * s), Psi = FMath::Frac(F.StridePhase - 0.5f * s);
		const bool bBeat = Psi < Psi0;          // its landing's moment has come
		Ft.Kind = EStep::Gait;
		if (Ft.Swinging())
		{
			if (bBeat)
			{
				Ft.Pos = Ft.To;
				Ft.Yaw = Ft.ToYaw;
				Ft.U = 1.0f;
				Ft.Lift = 0.0f;
				Ft.Down = 0.0f;
				Ft.Pitch = LandPitch;
				continue;
			}
			const float U = FMath::Clamp((Psi - F.StrideLift[s]) / FMath::Max(1.0f - F.StrideLift[s], 0.05f), 1e-3f, 0.999f);
			Ft.U = U;
			if (U < 0.75f)
			{
				// aimed again through most of its swing, as he speeds up, slows or turns
				FVector2D Want;
				Aim(s, (1.0f - Psi) * 2.0f * Period, Want, Ft.ToYaw);
				Ft.To += (Want - Ft.To) * (1.0f - FMath::Exp(-Dt / 0.04f));
			}
			const float H = MinJerk(U);
			Ft.Pos = FMath::Lerp(Ft.From, Ft.To, H);
			Ft.Yaw = Ft.FromYaw + FMath::FindDeltaAngleDegrees(Ft.FromYaw, Ft.ToYaw) * H;
			// the ball's height: a walk's toes clear the sand by a few centimetres; a jog's foot is picked up behind
			// (the knee folds and comes through), higher the faster he goes
			const float High = FMath::Lerp(3.0f, 8.0f + 0.04f * FMath::Min(Speed, 350.0f), Jog) * (0.45f + 0.55f * FMath::Clamp(Speed / 150.0f, 0.0f, 1.0f));
			Ft.Lift = High * FMath::Sin(UE_PI * FMath::Pow(U, 0.8f));
			// the heel: still up as it leaves, higher behind in a jog, then the toes up for the landing
			const float Peak = FMath::Max(Ft.Rest, FMath::Lerp(Ft.Rest, 34.0f + 0.1f * FMath::Min(Speed, 350.0f), Jog * Moving));
			Ft.Pitch = U < 0.3f ? FMath::Lerp(Ft.Rest, Peak, Smooth(U / 0.3f)) : FMath::Lerp(Peak, LandPitch, Smooth((U - 0.3f) / 0.55f));
			continue;
		}
		Ft.Down += Dt;
		// on the ground: a heel strike rolls flat in the first quarter of the stance; as the pelvis passes over the
		// ball the heel comes up, so the leg reaches the push-off without pulling the pelvis down
		const float Over = float(FVector2D::DotProduct(F.Body - Ft.Pos, Dir));
		const float Roll = LandPitch * (1.0f - Smooth(Ft.Down / FMath::Max(0.25f * Contact, 0.03f)));
		const float From = FMath::Lerp(4.0f, -2.0f, Jog);
		const float Rise = OffPitch * Smooth((Over - From) / FMath::Max(OffAt - From, 10.0f)) * Moving;
		const float PitchWant = Over > From ? FMath::Max(Rise, FMath::Min(Roll, 0.0f)) : Roll;
		Ft.Pitch += (PitchWant - Ft.Pitch) * (1.0f - FMath::Exp(-Dt / 0.03f));
		// it leaves when its share of the cycle is over (not so late that it would be thrown forward in a frame or two)
		if (!bStopping && !bBeat && Psi >= StanceFrac && Psi < 0.8f)
		{
			F.StrideLift[s] = Psi;
			Ft.From = Ft.To = Ft.Pos;
			Ft.FromYaw = Ft.ToYaw = Ft.Yaw;
			Ft.Rest = Ft.Pitch;                 // the heel's lift as it leaves (the swing starts from it)
			Ft.Dur = FMath::Max((1.0f - Psi) * 2.0f * Period, 0.05f);
			Ft.U = 1e-3f;
			// its first aim (the swing goes on correcting it)
			Aim(s, (1.0f - Psi) * 2.0f * Period, Ft.To, Ft.ToYaw);
		}
	}
	F.Quiet = 0.0f;
	if (bStopping && !F.Feet[0].Swinging() && !F.Feet[1].Swinging())
	{
		// stopped: the fighting steps take over from where the feet are (and turn him into his guard)
		F.bStride = false;
		for (int32 s = 0; s < 2; ++s)
		{
			F.Feet[s].Kind = EStep::None;
			F.Feet[s].Rest = s == 0 ? F.Stance.FrontHeel : F.Stance.RearHeel;
		}
		F.Pending = -1;
		F.bTurnStep = false;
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
			// (in the line the feet stand side by side: the lead need be no further ahead than its place there, or
			// the rule would hold the feet off their places and the step be planned again without end)
			const float Stand = FMath::Clamp(F.Salute.Value * 4.0f, 0.0f, 1.0f);
			A = FMath::Clamp(A, FMath::Lerp(18.0f, 2.0f, Stand), St.Long + 75.0f);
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
	if (F.bStride)
	{
		// on his way: the pelvis goes with him (the feet are placed for where it will be), carried a little towards
		// the foot that bears him. Up and down with the stride: a walk is highest over the standing foot and lowest
		// with both feet down; a jog is lowest over the foot and highest in the air. Never above what a planted leg
		// reaches (the heel's rise at the push-off is counted).
		float Period, Contact;
		const float Speed = float(F.Vel.Size());
		StrideTiming(Speed, F.StrideJog, F.Seed, Period, Contact);
		const float Go = FMath::Clamp(Speed / 150.0f, 0.0f, 1.0f);
		const float Ph = UE_TWO_PI * F.StridePhase;
		const FVector2D Rt2 = Flat(RightOf(F.Yaw));
		const FVector2D Target = F.Pos + F.Vel * 0.04f + Rt2 * (-FMath::Lerp(2.0f, 1.0f, F.StrideJog) * FMath::Sin(Ph) * Go);
		Spring(F.Body.X, F.BodyVel.X, Target.X, 0.04f, Dt);
		Spring(F.Body.Y, F.BodyVel.Y, Target.Y, 0.04f, Dt);
		F.IntentVel = F.Vel;
		F.IntentPrev = F.Pos;
		const float Low = 0.5f * FMath::Clamp(Contact / (2.0f * Period), 0.3f, 0.7f);      // a jog's lowest: the middle of the stance
		const float Bob = FMath::Lerp(-2.3f * FMath::Cos(2.0f * Ph), -2.6f * FMath::Cos(2.0f * (Ph - UE_TWO_PI * Low)), F.StrideJog) * Go;
		float Drop = 0.0f;
		for (int32 s = 0; s < 2; ++s)
		{
			FFoot& Ft = F.Feet[s];
			Ft.Load += ((Ft.Swinging() ? 0.0f : 0.5f) - Ft.Load) * (1.0f - FMath::Exp(-Dt / 0.05f));
			// a foot coming down counts more and more through the second half of its swing, so the pelvis is
			// already where the leg will reach when it lands
			const float Bears = Ft.Swinging() ? Smooth((Ft.U - 0.5f) / 0.5f) : 1.0f;
			if (Bears <= 0.0f)
			{
				continue;
			}
			const FVector2D Hip = F.Body + Rt2 * (s == 0 ? -10.0f : 10.0f);
			const float PR = FMath::DegreesToRadians(Ft.Pitch);
			const FVector2D Toe = Flat(Fwd(Ft.Yaw));
			// the ankle as Joints places it: about the ball with the heel up, about the heel with the toes up
			const FVector2D AnkleAt = Ft.Pitch >= 0.0f ? Ft.Pos + Toe * (-12.0f * FMath::Cos(PR) + 8.0f * FMath::Sin(PR)) : Ft.Pos + Toe * (-18.0f + 6.0f * FMath::Cos(PR) + 8.0f * FMath::Sin(PR));
			const float AnkleZ = Ft.Pitch >= 0.0f ? 12.0f * FMath::Sin(PR) + 8.0f * FMath::Cos(PR) : -6.0f * FMath::Sin(PR) + 8.0f * FMath::Cos(PR);
			const float H = float(FVector2D::Distance(Hip, AnkleAt));
			const float MaxZ = AnkleZ + Ft.Lift + FMath::Sqrt(FMath::Max(StrideReach * StrideReach - H * H, 100.0f));
			Drop = FMath::Max(Drop, Bears * (P.PelvisZ + Bob - MaxZ));
		}
		F.BodyZ.Target = Bob - Drop;
		F.BodyZ.Step(Dt, 0.03f);
		F.HipTurn.Step(Dt, 0.06f);
		UpdateBalance(F, Dt);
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
	const FVector2D Intent = F.Pos + Flat(Fw) * P.Lunge + Flat(RightOf(F.Yaw)) * (F.Sway.Value - P.Lat - P.Aside);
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
	if (F.Defeat >= 0 && F.Balance != EBalance::Steady)
	{
		// brought down: the pelvis where the defeat's moves put it (they are made from the topple of a body over its
		// heels, BuildMoves), not lagging behind on its spring, which bent the legs; eased in over the stagger's first
		// tenth of a second from where it was
		const FVector2D Want = Intent;
		const FVector2D Was = F.Body;
		const float In = F.Balance == EBalance::Stumble ? FMath::Clamp(F.BalanceTime / 0.1f, 0.0f, 1.0f) : 1.0f;
		Spring(F.Body.X, F.BodyVel.X, Target.X, St.Settle, Dt);
		Spring(F.Body.Y, F.BodyVel.Y, Target.Y, St.Settle, Dt);
		F.Body = FMath::Lerp(F.Body, Want, In);
		F.BodyVel = Dt > 0.0f ? (F.Body - Was) / Dt : F.BodyVel;
	}
	else
	{
		Spring(F.Body.X, F.BodyVel.X, Target.X, F.bGait ? 0.09f : St.Settle, Dt);
		Spring(F.Body.Y, F.BodyVel.Y, Target.Y, F.bGait ? 0.09f : St.Settle, Dt);
	}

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
		// (standing in the line the legs are all but straight)
		const float Reach = FMath::Lerp(CrouchReach, StandReach, FMath::Clamp(F.Salute.Value * 4.0f, 0.0f, 1.0f));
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
	// (going over in a defeat, and getting up again, the pelvis is where the move has it: the legs straighten and the
	// feet are drawn after it, rather than the body sinking onto bent knees over a foot left behind)
	const bool bDefeatFall = F.Defeat >= 0 && F.Balance != EBalance::Steady;
	F.BodyZ.Target = bDefeatFall ? 0.0f : Bob + Bounce + RunRise - Drop;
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
	(void)Recover;                                // (no longer a fall: a stagger he always recovers from)
	switch (F.Balance)
	{
	case EBalance::Steady:
		if (bShoved && (Outside > 3.0f || F.bKnockdown))
		{
			UE_LOG(LogTemp, Display, TEXT("Colosseum: %s off balance, %.0f cm outside"), F.Kind == EKind::Thraex ? TEXT("thraex") : TEXT("other"), Outside);
			F.Balance = EBalance::Stumble;
			F.BalanceTime = 0.0f;
			F.Action = F.Defeat >= 0 ? &DefeatMove(F, 0) : &Reacts.FindChecked(F.Kind)[0];      // the guard broken, arms out
			F.ActionClock = 0.0f;
		}
		break;
	case EBalance::Stumble:
		if (F.FallIn >= 0.0f)
		{
			// wounded: he reels, and his legs go under him a moment after the blow
			F.FallIn -= Dt;
			if (F.FallIn < 0.0f)
			{
				F.Balance = EBalance::Falling;
				F.BalanceTime = 0.0f;
				F.Action = F.Defeat >= 0 ? &DefeatMove(F, 1) : &Reacts.FindChecked(F.Kind)[1];
				F.ActionClock = 0.0f;
				F.FallIn = -1.0f;
				UE_LOG(LogTemp, Display, TEXT("BlowLog t=%.3f fig %d falls"), Clock, int32(&F - Figures.GetData()));
				for (int32 b = 0; b < Bouts.Num(); ++b)
				{
					if (Bouts[b].A == int32(&F - Figures.GetData()) || Bouts[b].B == int32(&F - Figures.GetData()))
					{
						AddFightKey(b, FString::Printf(TEXT("fig %d falls"), int32(&F - Figures.GetData())));
					}
				}
			}
		}
		else if (F.bKnockdown && F.BalanceTime > 0.12f && F.Defeat < 0)
		{
			F.Balance = EBalance::Falling;               // the recovery failed
			F.BalanceTime = 0.0f;
			F.Action = &Reacts.FindChecked(F.Kind)[1];
			F.ActionClock = 0.0f;
			F.bFallCounted = false;
		}
		else if ((Outside < 0.0f && F.PushVel.Size() < 25.0f && F.BalanceTime > 0.5f) || F.BalanceTime > 1.6f)
		{
			// caught himself (a shove or a shield blow staggers a man but does not put him down: only a wound does)
			F.Balance = EBalance::Steady;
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
			F.Defeat = -1;
			F.DownOff = FVector2D::ZeroVector;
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
	// (raised by what it took last to keep every part of him above the sand: kneeling, falling, lying; see the end)
	const float Lift = bOldFeet ? 0.0f : F.GroundLift;
	const FVector Pelvis = FVector(F.Body, 0.0) + Up * (P.PelvisZ + F.BodyZ.Value + Lift);
	const FVector BodyRoot = FVector(F.Body, 0.0) - Fw * P.Lunge + Rt * P.Aside + Up * Lift;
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
	FVector Rs = Rt * FMath::Cos(Turn) + Fw * FMath::Sin(Turn);     // the shoulders' right
	FVector Fs = FVector::CrossProduct(Rs, Up).GetSafeNormal();      // and their forward
	const FVector Fs0 = Fs, Rs0 = Rs;                               // (level: the shield's tilt is from them)
	{
		// a man going over (a defeat's fall, lying, getting up): the shoulders and the hips turned with the trunk, so
		// lying on his back his chest faces up and on his side his shoulders are one above the other (below 40 degrees
		// off upright, every other move, they stay level, as they always were)
		const float Tip = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(Spine | Up), -1.0f, 1.0f)));
		const float TipW = FMath::SmoothStep(40.0f, 55.0f, Tip);
		if (TipW > 0.0f)
		{
			const FQuat Q = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(Up, Spine), TipW);
			Rs = Q.RotateVector(Rs).GetSafeNormal();
			Fs = Q.RotateVector(Fs).GetSafeNormal();
			S.PelvisRt = Q.RotateVector(S.PelvisRt).GetSafeNormal();
		}
	}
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
	S.Blade = (P.Blade.X * Fw - P.Blade.Y * Rt + P.Blade.Z * Up).GetSafeNormal();
	if (!bOldFeet)
	{
		// a blow steered onto its mark (AimBlow), the shield knocked back by a blow it caught, and what the contact solve
		// moved this tick (a blade stopped where it meets, a shield held off a body)
		if (F.AimW > 0.0f)
		{
			const float W = FMath::Clamp(F.AimW, 0.0f, 1.0f);
			S.Hand[1] = FMath::Lerp(S.Hand[1], F.AimHand, W);
			if (bRet && P.Net >= 0.5f)
			{
				S.Hand[0] = FMath::Lerp(S.Hand[0], F.AimHand + F.AimDir.GetSafeNormal() * 60.0f, W);   // the trident in both hands
			}
			S.Blade = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(S.Blade, F.AimDir.GetSafeNormal()), W).RotateVector(S.Blade).GetSafeNormal();
		}
		S.Hand[0] += F.JoltDir * F.Jolt.Value + F.BeatVec * F.BeatW;
		S.Hand[0] += F.HandFix[0];
		S.Hand[1] += F.HandFix[1];
	}
	// his weapon struck out of his hand: where it is in its flight, or where it lies; as he gets up his right hand goes
	// down to it and takes it up (Animate: the grip)
	S.bWeaponLoose = F.bWeaponOff && !bOldFeet;
	FQuat LooseQ = FQuat::Identity;
	if (S.bWeaponLoose)
	{
		F.FlyAt(F.FlyTime, S.WeaponAt, LooseQ);
	}
	if (F.PickW.Value > 0.001f && !bOldFeet)
	{
		S.Hand[1] = FMath::Lerp(S.Hand[1], F.PickAt, FMath::Clamp(F.PickW.Value, 0.0f, 1.0f));
	}
	if (!bOldFeet)
	{
		// the fists never below the sand; the trident held in both hands with its head clear of it (the fore hand raised)
		for (int32 s = 0; s < 2; ++s)
		{
			S.Hand[s].Z = FMath::Max(S.Hand[s].Z, 5.3);
		}
		if (bRet && P.Net >= 0.5f)
		{
			const FVector A = S.Hand[0] - S.Hand[1];
			const float Len = float(A.Size());
			if (Len > 1.0f)
			{
				const float Need = (4.5f - float(S.Hand[1].Z)) * Len / 171.0f;
				S.Hand[0].Z = S.Hand[1].Z + FMath::Max(float(A.Z), Need);
			}
		}
	}
	// shields: the grip in the left fist, 5 cm behind the middle of the face; facing forward, tipped by Tilt; the lower
	// edge swung forward off his own knees (ShieldSwing); face down on the sand beside him when he lies, tipping over
	// as he goes down and back as he rises; dropped flat on the sand in an appeal
	S.bShieldDropped = F.Appeal.Value > 0.4f;
	{
		// (Tilt below 0 tips the top back and the face up: lying, the board is face up on the sand at his left side)
		const float TiltRad = FMath::DegreesToRadians(P.Tilt) - (bOldFeet ? 0.0f : F.ShieldSwing);
		const FVector U = Up * FMath::Cos(TiltRad) + Fs0 * FMath::Sin(TiltRad);
		const FVector Fc = Fs0 * FMath::Cos(TiltRad) - Up * FMath::Sin(TiltRad);
		S.ShieldU = S.bShieldDropped ? Fw : U.GetSafeNormal();
		S.ShieldR = S.bShieldDropped ? Rt : Rs0;
		S.ShieldF = S.bShieldDropped ? Up : Fc.GetSafeNormal();
		S.ShieldC = S.bShieldDropped ? World(F, FVector(45 + F.DownOff.X, 40 + F.DownOff.Y, 9)) : S.Hand[0] + S.ShieldF * GripBack;
		if (bOldFeet && !S.bShieldDropped)
		{
			S.ShieldC = S.Hand[0] + Fs * 7.0f;
			S.ShieldF = Fs;
		}
		// no part of the board below the sand: a dropped board lies on its rim; a held one is lifted with the fist
		FBoard Bd;
		if (!bOldFeet && BoardOf(K, Bd))
		{
			if (S.bShieldDropped)
			{
				S.ShieldC.Z = Bd.Sag + Bd.Thick + 1.0f;
			}
			else
			{
				const FVector Fb = S.ShieldF.GetSafeNormal(), Ub = S.ShieldU.GetSafeNormal(), Rb = FVector::CrossProduct(Ub, Fb).GetSafeNormal();
				const float Low = -FMath::Abs(float(Rb.Z)) * (Bd.W + 0.5f) - FMath::Abs(float(Ub.Z)) * (Bd.H + 1.0f)
					+ FMath::Min(float(Fb.Z) * 0.5f, float(Fb.Z) * (-Bd.Sag - Bd.Thick - 0.5f));
				const float Boss = float(Fb.Z) * Bd.BossF - Bd.BossR;
				const float Below = 0.5f - (float(S.ShieldC.Z) + FMath::Min(Low, Boss));
				if (Below > 0.0f)
				{
					S.Hand[0].Z += Below;
					S.ShieldC.Z += Below;
				}
			}
		}
	}

	for (int32 s = 0; s < 2; ++s)
	{
		const float Side = s == 0 ? -1.0f : 1.0f;
		// the elbow's side: back, out and down (a hand drawn back to the hip or chest folds the arm with the elbow behind
		// it, a thrust has it out and down), and out and forward when the hand is raised above the shoulder (a cut from
		// above, a spear held high); a pole lying along the arm would leave the side to chance
		const float Raised = FMath::Clamp(float(S.Hand[s].Z - S.Sh[s].Z) / 30.0f, 0.0f, 1.0f);
		const FVector Low = -Up * 0.5f + Rt * (0.6f * Side) - Fw * 0.8f;
		// (a hand carried back and out along that line, a spear drawn back, or across in front of him, the trident's
		// fore hand: there the pole would lie along the arm; out and down instead)
		const float Along = FMath::Abs(float(Low.GetSafeNormal() | (S.Hand[s] - S.Sh[s]).GetSafeNormal()));
		const FVector LowSafe = FMath::Lerp(Low, Rt * Side - Up * 0.6f, FMath::SmoothStep(0.65f, 0.85f, Along));
		const FVector Pole = FMath::Lerp(LowSafe, Rt * Side - Up * 0.35f + Fw * 0.15f, Raised);
		S.Elbow[s] = Bend(S.Sh[s], S.Hand[s], 29.0f, 27.0f, Pole, F.ArmSide[s], S.ArmSide[s]);
	}
	// the weapon in the fist: within what the wrist allows. A fist holds its grip across the palm, slanted 15 degrees
	// along the knuckles (AGhostGladiator: the hole of the fist); with the wrist straight the blade leaves it 75 degrees
	// from the forearm's line, with the wrist bent to the little finger's side (40 degrees at most) 35, bent the other
	// way (20 at most) 95. Its edge faces where the knuckles do: the plane of the blade and the forearm.
	{
		const int32 h = bRet && P.Net < 0.5f ? 0 : 1;
		const FVector Fore = (S.Hand[h] - S.Elbow[h]).GetSafeNormal();
		if (!bOldFeet && !(bRet && P.Net >= 0.5f) && !Fore.IsNearlyZero())
		{
			const float Ang = FMath::Acos(FMath::Clamp(float(Fore | S.Blade), -1.0f, 1.0f));
			const float Lo = FMath::DegreesToRadians(35.0f), Hi = FMath::DegreesToRadians(100.0f);
			const FVector Across = (S.Blade - Fore * (Fore | S.Blade)).GetSafeNormal();
			if (!Across.IsNearlyZero() && (Ang < Lo || Ang > Hi))
			{
				const float A = FMath::Clamp(Ang, Lo, Hi);
				S.Blade = (Fore * FMath::Cos(A) + Across * FMath::Sin(A)).GetSafeNormal();
			}
		}
		// the point and the butt clear of the sand: the weapon pitched no further down (or up, a long shaft's butt)
		// than the fist's height allows
		if (!bOldFeet && !(bRet && P.Net >= 0.5f))
		{
			const float Front = bRet ? 112.0f : K == EKind::Hoplomachus ? 132.0f : K == EKind::Thraex ? 46.0f : 48.0f;
			const float BackL = bRet ? 76.0f : K == EKind::Hoplomachus ? 67.0f : 9.0f;
			const float RF = bRet ? 4.0f : K == EKind::Hoplomachus ? 2.0f : 1.5f, RB = bRet ? 1.6f : K == EKind::Hoplomachus ? 1.4f : 3.0f;
			// (with room for the drawn fist's turn, which lags a fast swing: AGhostGladiator's limit)
			const float Room = bRet || K == EKind::Hoplomachus ? 6.0f : 2.5f;
			const float Lo = -(float(S.Hand[h].Z) - RF - Room) / Front, Hi = (float(S.Hand[h].Z) - RB - Room) / BackL;
			const FVector Flat2 = FVector(S.Blade.X, S.Blade.Y, 0.0);
			if (Lo <= Hi && (S.Blade.Z < Lo || S.Blade.Z > Hi) && !Flat2.IsNearlyZero())
			{
				const float Z = FMath::Clamp(float(S.Blade.Z), Lo, Hi);
				S.Blade = Flat2.GetSafeNormal() * FMath::Sqrt(FMath::Max(1.0f - Z * Z, 0.0f)) + Up * Z;
			}
		}
		FVector Edge = Fore - S.Blade * (Fore | S.Blade);
		S.BladeEdge = Edge.SizeSquared() > 1e-4 ? Edge.GetSafeNormal() : FVector::CrossProduct(S.Blade, Rt).GetSafeNormal();
	}
	if (S.bWeaponLoose)
	{
		// (out of his hand the weapon turns as it flies, and lies flat; FSkel's frame for it is the fist's: X along the
		// blade, Z its edge)
		S.Blade = LooseQ.GetAxisX();
		S.BladeEdge = LooseQ.GetAxisZ();
	}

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
		float Pitch = bKneeling ? FMath::Lerp(Ft.Pitch, 55.0f, P.Kneel) : Ft.Pitch;
		if (P.Toe > 0.5f)
		{
			Pitch = FMath::Lerp(Pitch, -P.Toe, FMath::Clamp(P.Toe / 8.0f, 0.0f, 1.0f));   // over his heels: the toes come up
		}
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
		FVector Pole = FMath::Lerp((Dir + Fw).GetSafeNormal() + Rt * (0.12f * Side), -Up + Fw * 0.4f, bKneeling ? P.Kneel : 0.0f);
		if (s == 1 && P.Kick > 0.01f)
		{
			// a push kick: the knee drawn up, the foot under it, then the sole driven into the other's board (KickAt, the
			// ankle 9 cm off its face), the toes up; from where the foot stood, along a curve through the chamber
			const FVector A0 = S.Ankle[s];
			FVector Hit = F.KickAt.IsNearlyZero() ? A0 + Fw * 70.0f + Up * 45.0f : F.KickAt;
			// (no further than the leg reaches from the hip, a little bent)
			const FVector HipToHit = Hit - S.Hip[s];
			if (HipToHit.Size() > 84.0)
			{
				Hit = S.Hip[s] + HipToHit.GetSafeNormal() * 84.0;
			}
			// (the chamber: the knee up ahead of him and the foot under it, so the shin swings out from below the knee,
			// not over from behind it)
			const FVector Chamber = S.Hip[s] + Fw * 30.0f - Up * 42.0f;
			const float U = P.Kick;
			S.Ankle[s] = A0 * double((1.0f - U) * (1.0f - U)) + Chamber * double(2.0f * U * (1.0f - U)) + Hit * double(U * U);
			FVector KDir = FVector(Hit.X - A0.X, Hit.Y - A0.Y, 0.0).GetSafeNormal();
			KDir = KDir.IsNearlyZero() ? Fw : KDir;
			const float KP = FMath::DegreesToRadians(-75.0f * U);
			const float KC = FMath::Cos(KP), KS = FMath::Sin(KP);
			auto KTurned = [&](float A, float B) { return KDir * (A * KC + B * KS) + Up * (-A * KS + B * KC); };
			const FVector Heel = S.Ankle[s] - KTurned(6.0f, 8.0f);
			S.Toe[s] = Heel + KTurned(24.0f, 0.0f);
			S.Ball[s] = Heel + KTurned(18.0f, 0.0f);
			S.FootDir[s] = KDir;
			S.FootPitch[s] = -75.0f * U;
			S.Planted[s] = false;
			Pole = (Fw + Up * 0.6f).GetSafeNormal();
		}
		if (F.Defeat >= 0 && F.Balance != EBalance::Steady)
		{
			// going over: a foot the body has gone beyond the leg's reach of comes with it (the front foot of a man
			// kicked over from his stance lifts; a man lying draws his feet in), the whole foot, not the ankle off it
			const FVector Off = S.Ankle[s] - S.Hip[s];
			const float Over = float(Off.Size()) - 85.5f;
			if (Over > 0.0f)
			{
				const FVector Pull = -Off.GetSafeNormal() * Over;
				S.Ankle[s] += Pull; S.Toe[s] += Pull; S.Ball[s] += Pull;
				S.Planted[s] = false;
			}
		}
		S.Knee[s] = Bend(S.Hip[s], S.Ankle[s], 44.0f, 43.0f, Pole, F.LegSide[s], S.LegSide[s]);
	}
	// nothing of him below the sand (the user's note: the legs of a falling man melted into it). Radii measured on the
	// body and kit in the rest pose: the knee with its greave or the quilted legging's knee 11.8 cm, else 9.5; the thigh
	// at the hip 13.4 (quilted) or 11; the trunk 13.5, the chest 10.5, the helmet as BuildShape, the upper arm 6.5.
	// A knee that would go down into the sand as he sits or lies back swings up about the line from hip to ankle (the
	// knee raised); if even that is too low, the foot under him slides out ahead until it clears. What is still too
	// low, a kneeling knee, his seat, his back, lifts the whole body by as much (GroundLift, eased back down when it is
	// no longer needed). AGhostGladiator keeps its drawn knees above the sand the same way.
	if (!bOldFeet)
	{
		const bool bQuilt = K == EKind::Thraex || K == EKind::Hoplomachus;
		const float KneeMin = bQuilt ? 11.8f : 9.5f;
		for (int32 s = 0; s < 2; ++s)
		{
			const bool bKneeling = s == 1 && P.Kneel > 0.3f;
			if (bKneeling || S.Knee[s].Z >= KneeMin)
			{
				continue;
			}
			// the knee for the foot where it is: the leg's own bend for that reach, its side kept as near the last as the
			// sand allows (turned about the hip-ankle line); false if even the highest knee is too low
			FVector Side = (S.Knee[s] - S.Hip[s]).GetSafeNormal();
			auto Place = [&]() -> bool
			{
				const FVector D = S.Ankle[s] - S.Hip[s];
				const float Dist = FMath::Clamp(float(D.Size()), 1.0f, 86.5f);
				const FVector Axis = D.GetSafeNormal();
				const float Along = (44.0f * 44.0f - 43.0f * 43.0f + Dist * Dist) / (2.0f * Dist);
				const float Out = FMath::Sqrt(FMath::Max(44.0f * 44.0f - Along * Along, 0.0f));
				const FVector C = S.Hip[s] + Axis * Along;
				const FVector Ua = PerpTo(Up, Axis);
				if (Ua.IsNearlyZero() || Out < 1.0f)
				{
					return float(C.Z) >= KneeMin;
				}
				FVector Was = PerpTo(Side, Axis);
				Was = Was.IsNearlyZero() ? Ua : Was;
				const FVector Va = FVector::CrossProduct(Axis, Ua);
				const float Need = (KneeMin - float(C.Z)) / (Out * float(Ua.Z));
				const float Lim = Need >= 1.0f ? 0.0f : Need <= -1.0f ? UE_PI : FMath::Acos(Need);
				const float Th = FMath::Clamp(FMath::Atan2(float(Was | Va), float(Was | Ua)), -Lim, Lim);
				Side = Ua * FMath::Cos(Th) + Va * FMath::Sin(Th);
				S.Knee[s] = C + Side * Out;
				return Need <= 1.0f;
			};
			// a man down with the foot under him: the foot slides out ahead of him, the leg straightening, until the
			// knee clears the sand (he does not sit on his heel, nor float above the sand)
			const FVector Way = (FVector(S.Ankle[s].X - S.Hip[s].X, S.Ankle[s].Y - S.Hip[s].Y, 0.0).GetSafeNormal() + Fw * 0.5f).GetSafeNormal();
			for (int32 k = 0; k < 16 && !Place(); ++k)
			{
				if (FVector::Dist(S.Ankle[s], S.Hip[s]) > 84.0f)
				{
					break;
				}
				const FVector Step = Way * 5.0f;
				S.Ankle[s] += Step;
				S.Toe[s] += Step;
				S.Ball[s] += Step;
			}
			F.LegSide[s] = Side;
			S.LegSide[s] = Side;
		}
		const float HeadR = bRet ? 11.0f : K == EKind::Murmillo ? 14.5f : bQuilt ? 13.5f : 12.5f;
		const FVector ChestC = S.Chest + S.Spine * 6.0f;
		float Clear = FMath::Min(float(FMath::Min((S.Pelvis + S.Spine * 2.0f).Z, ChestC.Z)) - 13.5f,
			float(FMath::Min((ChestC - S.Rs * 9.0f).Z, (ChestC + S.Rs * 9.0f).Z)) - 10.5f);
		Clear = FMath::Min(Clear, float(FMath::Min((S.Head + S.HeadUp * 2.0f).Z, (S.Head + S.HeadUp * 9.0f).Z)) - HeadR);
		for (int32 s = 0; s < 2; ++s)
		{
			Clear = FMath::Min(Clear, float(S.Hip[s].Z) - (bQuilt ? 13.4f : 11.0f));
			// (a knee only as it kneels: a leg that is not kneeling clears the sand itself, above)
			if (s == 1 && P.Kneel > 0.3f)
			{
				Clear = FMath::Min(Clear, float(S.Knee[s].Z) - KneeMin);
			}
			Clear = FMath::Min(Clear, float(FMath::Min(S.Sh[s].Z, S.Elbow[s].Z)) - 6.5f);
		}
		Clear -= 0.5f;
		if (bAdvance)
		{
			if (Clear < -0.05f)
			{
				// (once more with the body raised; the second pass does not advance the clocks)
				F.GroundLift = Lift - Clear;
				Joints(F, S);
				return;
			}
			F.GroundLift = FMath::Max(0.0f, Lift - FMath::Min(Clear, 40.0f * SideDt));
		}
	}
	S.bGait = F.bGait;
	S.Balance = int32(F.Balance);
	S.Defeat = F.Defeat;
	// where the other may take hold: over his shield's rim, or (no shield) his weapon wrist
	F.GrabPoint = bRet ? S.Hand[1] : S.ShieldC + S.ShieldU * 30.0f - S.ShieldF * 4.0f;
	{
		// the other's kick put on his board's face low down, where it is drawn (GetSkel)
		if (Figures.IsValidIndex(F.Opp) && !Figures[F.Opp].BoardLow.IsNearlyZero())
		{
			F.KickAt = Figures[F.Opp].BoardLow + Figures[F.Opp].BoardN.GetSafeNormal() * 9.0f;
		}
	}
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

bool AColosseumArena::GetBoard(EKind Kind, float& HalfW, float& HalfH, float& Sag, float& Thick)
{
	FBoard Bd;
	if (!BoardOf(Kind, Bd))
	{
		return false;
	}
	HalfW = Bd.W;
	HalfH = Bd.H;
	Sag = Bd.Sag;
	Thick = Bd.Thick;
	return true;
}

bool AColosseumArena::GetSkel(int32 Index, FSkel& Out) const
{
	if (!bReady || !Figures.IsValidIndex(Index))
	{
		return false;
	}
	const FFigure& F = Figures[Index];
	Joints(F, Out);
	Settle(F, Out);
	// his board's face low down as it is drawn (settled against him and the other man): a kick's mark (Joints)
	FBoard Bd;
	F.BoardLow = F.Kind != EKind::Retiarius && !Out.bShieldDropped && BoardOf(F.Kind, Bd) ? Out.ShieldC - Out.ShieldU * (0.4f * Bd.H) : FVector::ZeroVector;
	F.BoardN = Out.ShieldF;
	return true;
}

void AColosseumArena::Settle(const FFigure& F, FSkel& S, bool bAgainstOther) const
{
	// The user's notes: "Face of gladiator in first shot goes through the shield", and blades that pass into what they
	// hit. What the fight decides (its contact solve, the blows' judging) is left as it is, so that its course and the
	// times of its hits and falls do not change; what is drawn of it is settled here, every frame, from the pose alone:
	// the board moved off whatever of his own head, trunk, legs or sword arm it would pass into (the shortest way off,
	// or slid along its face, below his eyes, off his thighs or aside, where the arm cannot hold it further out; a man
	// down has it slid off his legs), and then his weapon drawn back along itself out of the other man's body and
	// shield. The arms follow by IK, each elbow kept on the side the fight gave it.
	static const bool bNoSettle = FParse::Param(FCommandLine::Get(), TEXT("ColosseumNoSettle"));     // (for measuring)
	if (bOldFeet || bNoSettle)
	{
		return;
	}
	const EKind K = F.Kind;
	const bool bRet = K == EKind::Retiarius;
	if (F.SettleClock != Clock)
	{
		F.SettleDt = F.SettleClock >= 0.0f ? FMath::Clamp(Clock - F.SettleClock, 0.0f, 0.1f) : 0.0f;
		F.SettleClock = Clock;
		F.FixShownWas = F.FixShownNow;
		F.FixVelWas = F.FixVelNow;
		F.Fix1ShownWas = F.Fix1ShownNow;
		F.Fix1VelWas = F.Fix1VelNow;
		F.SwingShownWas = F.SwingShownNow;
		F.SwingVelWas = F.SwingVelNow;
		F.BoardHandWas = F.BoardHandNow;
		F.BoardHandVelWas = F.BoardHandVelNow;
		F.BoardRotWas = F.BoardRotNow;
		F.BoardRotVelWas = F.BoardRotVelNow;
		F.HeldCWas = F.HeldCNow;
		F.HeldQWas = F.HeldQNow;
		F.LieCWas = F.LieCNow;
		F.LieQWas = F.LieQNow;
		F.ShieldOffWas = F.ShieldOffNow;
		F.ShieldTurnWas = F.ShieldTurnNow;
		F.WeaponOffWas = F.WeaponOffNow;
		for (int32 s = 0; s < 2; ++s)
		{
			F.HandWas[s][1] = F.HandWas[s][0];
			F.HandWas[s][0] = F.HandNow[s];
		}
		F.BoardWas[1] = F.BoardWas[0];
		F.BoardWas[0] = F.BoardNow;
		F.BoardCWas[1] = F.BoardCWas[0];
		F.BoardCWas[0] = F.BoardCNow;
		for (int32 s = 0; s < 2; ++s)
		{
			F.OutWas[s][1] = F.OutWas[s][0];
			F.OutWas[s][0] = F.OutNow[s];
		}
	}
	// (from last tick's settling, eased off by a fifth: it lets go once it is no longer needed)
	constexpr float Keep = 0.8f, MaxStep = 9.0f;
	auto PerpTo = [](const FVector& V, const FVector& Axis) { return (V - Axis * FVector::DotProduct(V, Axis)).GetSafeNormal(); };
	auto ReBend = [&S, &PerpTo](int32 s)
	{
		const FVector D = S.Hand[s] - S.Sh[s];
		const float Dist = FMath::Clamp(float(D.Size()), 1.0f, 29.0f + 27.0f - 0.5f);
		const FVector Axis = D.GetSafeNormal();
		S.Hand[s] = S.Sh[s] + Axis * Dist;
		const float Along = (29.0f * 29.0f - 27.0f * 27.0f + Dist * Dist) / (2.0f * Dist);
		const float Out = FMath::Sqrt(FMath::Max(29.0f * 29.0f - Along * Along, 0.0f));
		FVector Side = PerpTo(S.ArmSide[s], Axis);
		Side = Side.IsNearlyZero() ? PerpTo(S.Elbow[s] - S.Sh[s], Axis) : Side;
		// never bent the wrong way: the elbow's side kept within 78 degrees of where Joints' pole wants it (back, out
		// and down; out and forward with the hand raised)
		const float Sd = s == 0 ? -1.0f : 1.0f;
		const FVector Upv = FVector::UpVector;
		const float Raised = FMath::Clamp(float(S.Hand[s].Z - S.Sh[s].Z) / 30.0f, 0.0f, 1.0f);
		const FVector Low = -Upv * 0.5f + S.Rt * (0.6f * Sd) - S.Fw * 0.8f;
		const float AlongLow = FMath::Abs(float(Low.GetSafeNormal() | Axis));
		const FVector LowSafe = FMath::Lerp(Low, S.Rt * Sd - Upv * 0.6f, FMath::SmoothStep(0.65f, 0.85f, AlongLow));
		const FVector Pole = FMath::Lerp(LowSafe, S.Rt * Sd - Upv * 0.35f + S.Fw * 0.15f, Raised).GetSafeNormal();
		const FVector Want = PerpTo(Pole, Axis);
		const float Clear = float(FVector::CrossProduct(Pole, Axis).Size());
		// (where the pole lies nearly along the arm, a folded arm, its side counts for less: the limit opens out smoothly
		// as the pole comes within 3 to 9 degrees of the arm's line)
		if (!Want.IsNearlyZero() && !Side.IsNearlyZero() && Clear > 0.05f)
		{
			const float MaxAng = FMath::DegreesToRadians(FMath::Lerp(180.0f, 78.0f, FMath::SmoothStep(0.05f, 0.15f, Clear)));
			const float Ang = FMath::Acos(FMath::Clamp(float(Side | Want), -1.0f, 1.0f));
			if (Ang > MaxAng)
			{
				// (turned about the arm's line towards the pole's side, the shorter way)
				const FVector Bi = FVector::CrossProduct(Want, Side).GetSafeNormal();
				const FVector Ax = (Bi | Axis) >= 0.0f ? Axis : -Axis;
				Side = Want * FMath::Cos(MaxAng) + FVector::CrossProduct(Ax, Want) * FMath::Sin(MaxAng);
			}
		}
		S.Elbow[s] = S.Sh[s] + Axis * Along + Side * Out;
		S.ArmSide[s] = Side;
	};
	// the fists as shown never jerk: each one's change from tick to tick departs from the last tick's by at most 12 cm
	// (the shield fist) or 20 (the weapon's), the jolts the fight's contact solve can give in one tick and take back
	// in the next; the board goes with its fist (or, laid down, stays where it lies)
	// (each of these follows the pose with a limited change of speed from tick to tick; where keeping its speed would
	// carry it further from the pose than stopping would, it stops, so that it closes on the pose and never swings
	// past it)
	// (a weapon fist, and both of the retiarius', keep their speed regardless: they are let swing through, for the
	// blade is settled after them)
	auto Follow = [](const FVector& W0, const FVector& W1, const FVector& Raw, float L, bool bStop = true)
	{
		const FVector Guess = W0 + (W0 - W1) * 0.9f;
		const FVector Out = Guess + (Raw - Guess).GetClampedToMaxSize(L);
		const FVector Still = W0 + (Raw - W0).GetClampedToMaxSize(L);
		return bStop && (Out - Raw).SizeSquared() > (Still - Raw).SizeSquared() ? Still : Out;
	};
	FBoard Bd;
	const bool bHasBoard = BoardOf(K, Bd);
	auto Smooth0 = [&]()
	{
		for (int32 s = 0; s < 2; ++s)
		{
			// (a shield fist and its board are not held to this: they are filtered together below, after the settling)
			if (s == 0 && bHasBoard)
			{
				F.HandNow[0] = S.Hand[0];
				continue;
			}
			if (!F.HandWas[s][1].IsNearlyZero() && !F.HandWas[s][0].IsNearlyZero())
			{
				const FVector Want = Follow(F.HandWas[s][0], F.HandWas[s][1], S.Hand[s], s == 0 ? 12.0f : 20.0f, s == 0 && !bRet);
				const FVector D = Want - S.Hand[s];
				S.Hand[s] += D;
				if (s == 0 && !S.bShieldDropped)
				{
					S.ShieldC += D;
				}
			}
			F.HandNow[s] = S.Hand[s];
		}
		// and the board turns no faster than it turned the tick before, and 8 degrees more
		if (!bHasBoard && !S.ShieldF.IsNearlyZero() && !S.ShieldU.IsNearlyZero())
		{
			FQuat Q = FRotationMatrix::MakeFromXZ(S.ShieldF, S.ShieldU).ToQuat();
			if (F.bBoardWas)
			{
				const float Was = F.BoardWas[0].AngularDistance(F.BoardWas[1]);
				const float Max = Was + FMath::DegreesToRadians(8.0f);
				const float Ang = F.BoardWas[0].AngularDistance(Q);
				if (Ang > Max)
				{
					Q = FQuat::Slerp(F.BoardWas[0], Q, Max / Ang);
					S.ShieldF = Q.GetAxisX();
					S.ShieldU = Q.GetAxisZ();
					S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
					if (!S.bShieldDropped)
					{
						S.ShieldC = S.Hand[0] + S.ShieldF * GripBack;
					}
				}
			}
			F.BoardNow = Q;
			F.bBoardWas = true;
			// nor moves from its course by more than 14 cm a tick (laid down, it is let fall; taken up, it is lifted)
			if (!F.BoardCWas[1].IsNearlyZero() && !F.BoardCWas[0].IsNearlyZero())
			{
				S.ShieldC = Follow(F.BoardCWas[0], F.BoardCWas[1], S.ShieldC, 14.0f);
				S.ShieldC.Z = S.bShieldDropped && BoardOf(K, Bd) ? FMath::Max(float(S.ShieldC.Z), Bd.Sag + Bd.Thick + 1.0f) : S.ShieldC.Z;
				if (!S.bShieldDropped)
				{
					S.Hand[0] = S.ShieldC - S.ShieldF.GetSafeNormal() * GripBack;     // (held: the fist with it)
					F.HandNow[0] = S.Hand[0];
				}
			}
			F.BoardCNow = S.ShieldC;
		}
	};
	// and last, what the settling itself does to the fists is held to the same rule, a little looser (22 cm): a blade
	// put right over two or three ticks rather than in one jump
	auto Final = [&]()
	{
		for (int32 s = 0; s < 2; ++s)
		{
			if (!F.OutWas[s][1].IsNearlyZero() && !F.OutWas[s][0].IsNearlyZero())
			{

				// (not a fist that has just been moved to keep the board off his body or the blade out of the other man:
				// that comes first)
				const bool bWeaponMoved = (F.WeaponOffNow - F.WeaponOffWas).Size() > 0.5f && (s == 1 || (bRet && S.Net >= 0.5f));
				const bool bBoardMoved = s == 0 && !S.bShieldDropped && F.ShieldOffNow.Size() >= 0.5f;
				if (!(s == 0 && bHasBoard) && !bWeaponMoved && !bBoardMoved && !(bRet && s == 0 && (F.WeaponOffNow - F.WeaponOffWas).Size() > 0.5f))
				{
					S.Hand[s] = Follow(F.OutWas[s][0], F.OutWas[s][1], S.Hand[s], 22.0f, s == 0 && !bRet);
				}
			}
		}
		ReBend(0);
		ReBend(1);
		if (!S.bShieldDropped && BoardOf(K, Bd))
		{
			S.ShieldC = S.Hand[0] + S.ShieldF.GetSafeNormal() * GripBack;
		}
		// no part of the board below the sand, whatever the settling and the smoothing have done to it (the same
		// measure as Joints': its lowest rim or boss); held, the fist is lifted with it
		if (BoardOf(K, Bd))
		{
			auto Below = [&]()
			{
				const FVector Fb = S.ShieldF.GetSafeNormal(), Ub = S.ShieldU.GetSafeNormal(), Rb = FVector::CrossProduct(Ub, Fb).GetSafeNormal();
				const float Low = -FMath::Abs(float(Rb.Z)) * (Bd.W + 0.5f) - FMath::Abs(float(Ub.Z)) * (Bd.H + 1.0f)
					+ FMath::Min(float(Fb.Z) * 0.5f, float(Fb.Z) * (-Bd.Sag - Bd.Thick - 0.5f));
				const float Boss = float(Fb.Z) * Bd.BossF - Bd.BossR;
				return 0.5f - (float(S.ShieldC.Z) + FMath::Min(Low, Boss));
			};
			const float B0 = Below();
			if (B0 > 0.0f)
			{
				S.ShieldC.Z += B0;
				if (!S.bShieldDropped)
				{
					S.Hand[0].Z += B0;
					ReBend(0);
					S.ShieldC = S.Hand[0] + S.ShieldF.GetSafeNormal() * GripBack;
					S.ShieldC.Z += FMath::Max(Below(), 0.0f);     // (and where the arm cannot reach so far, the board a little up in the grip)
				}
			}
		}
		F.OutNow[0] = S.Hand[0];
		F.OutNow[1] = S.Hand[1];
	};
	// the board laid down for an appeal and taken up again without a jump: before it is let go it is carried down to
	// where it will lie, and before it is taken up the fist goes down to it
	// (a lambda: the physics bodies are given it too)
	auto AppealBoard = [&]()
	{
		if (BoardOf(K, Bd) && S.Appeal > 0.2f && S.Appeal < 0.6f)
		{
			FVector DC = World(F, FVector(45, 40, 9));
			DC.Z = Bd.Sag + Bd.Thick + 1.0f;
			const FVector DF = FVector::UpVector, DU = S.Fw;
			if (S.bShieldDropped)
			{
				const float W = 1.0f - FMath::SmoothStep(0.4f, 0.6f, S.Appeal);
				S.Hand[0] = FMath::Lerp(S.Hand[0], DC - DF * GripBack, W);
			}
			else
			{
				const float W = FMath::SmoothStep(0.2f, 0.4f, S.Appeal);
				const FQuat Q = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(S.ShieldF.GetSafeNormal(), DF), W);
				S.ShieldF = Q.RotateVector(S.ShieldF);
				S.ShieldU = Q.RotateVector(S.ShieldU);
				const FQuat Q2 = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(PerpTo(S.ShieldU, DF), DU), W);
				S.ShieldF = Q2.RotateVector(S.ShieldF).GetSafeNormal();
				S.ShieldU = Q2.RotateVector(S.ShieldU).GetSafeNormal();
				S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
				S.ShieldC = FMath::Lerp(S.ShieldC, DC, W);
				S.Hand[0] = S.ShieldC - S.ShieldF * GripBack;
			}
		}
	};
	// The user's note after film 4: "shields also shake significantly for no reason, and so does attacker left arm".
	// Measured (renders/glad_shake): the shield fist's pose is smooth, but the contact solve's correction of it
	// (HandFix[0]) and its swing of the board off his knees (ShieldSwing) flip to and fro from tick to tick, by up to
	// 30 cm and 18 degrees a tick squared, as the solve pushes and lets go on alternate ticks. The fight keeps its own
	// values; what is shown takes them through a critically damped filter (70 ms), which passes their course and
	// drops the flicker. What that leaves of the board in his body is settled below.
	{
		auto Damp = [](float X, float V, float Target, float Dt, float Smooth, float& OutV)
		{
			const float W = 2.0f / Smooth, E = FMath::Exp(-W * Dt), D = X - Target, Tmp = (V + W * D) * Dt;
			OutV = (V - W * Tmp) * E;
			return Target + (D + Tmp) * E;
		};
		constexpr float FixSmooth = 0.07f, SwingSmooth = 0.07f;
		const FVector RawFix = F.HandFix[0], RawFix1 = F.HandFix[1];
		const float RawSwing = F.ShieldSwing;
		// every man is drawn through Chaos (UGladiatorPhysRig; -ColosseumNoPhysBodies: not), which is given the pose
		// without the contact solve's own moves of the fists and of the board (they are what contact the bodies
		// themselves now settle), and none of the settling below; but while he lays his board down for an appeal and
		// takes it up again (S.Appeal from 0.05), all of it as for any man: the board is then carried on the pose, clear of
		// him (taken up on the raw pose, it went through his face, up to 13 cm, as it rose)
		static const bool bPhysBodies = !FParse::Param(FCommandLine::Get(), TEXT("ColosseumNoPhysBodies"));
		if (bPhysBodies && S.Appeal < 0.05f)
		{
			S.Hand[0] -= RawFix;
			S.Hand[1] -= RawFix1;
			for (int32 h = 0; h < 2; ++h)
			{
				S.Hand[h].Z = FMath::Max(S.Hand[h].Z, 5.3);
			}
			ReBend(0);
			ReBend(1);
			if (!S.bShieldDropped && bHasBoard)
			{
				if (FMath::Abs(RawSwing) > 1e-5f)
				{
					const FQuat Q(S.Rs.GetSafeNormal(), RawSwing);
					S.ShieldF = Q.RotateVector(S.ShieldF).GetSafeNormal();
					S.ShieldU = Q.RotateVector(S.ShieldU).GetSafeNormal();
					S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
				}
				S.ShieldC = S.Hand[0] + S.ShieldF * GripBack;
			}
			// (the board laid down and taken up as below, the fist carried to it)
			AppealBoard();
			ReBend(0);
			return;
		}
		if (!F.bShownInit || F.SettleDt <= 0.0f)
		{
			if (!F.bShownInit)
			{
				F.Fix1ShownWas = RawFix1;
				F.Fix1VelWas = FVector::ZeroVector;
				F.FixShownWas = RawFix;
				F.SwingShownWas = RawSwing;
				F.FixVelWas = FVector::ZeroVector;
				F.SwingVelWas = 0.0f;
				F.bShownInit = true;
			}
			F.FixShownNow = F.FixShownWas;
			F.FixVelNow = F.FixVelWas;
			F.Fix1ShownNow = F.Fix1ShownWas;
			F.Fix1VelNow = F.Fix1VelWas;
			F.SwingShownNow = F.SwingShownWas;
			F.SwingVelNow = F.SwingVelWas;
		}
		else
		{
			for (int32 c = 0; c < 3; ++c)
			{
				float V;
				F.FixShownNow[c] = Damp(float(F.FixShownWas[c]), float(F.FixVelWas[c]), float(RawFix[c]), F.SettleDt, FixSmooth, V);
				F.FixVelNow[c] = V;
				F.Fix1ShownNow[c] = Damp(float(F.Fix1ShownWas[c]), float(F.Fix1VelWas[c]), float(RawFix1[c]), F.SettleDt, FixSmooth, V);
				F.Fix1VelNow[c] = V;
			}
			float V;
			F.SwingShownNow = Damp(F.SwingShownWas, F.SwingVelWas, RawSwing, F.SettleDt, SwingSmooth, V);
			F.SwingVelNow = V;
		}
		if (!bOldFeet)
		{
			// (the weapon fist's the same way: the solve stops a blade on what it meets and lets it go again on alternate
			// ticks; the trident in both hands is moved as one, by the weapon fist's, or the shaft would turn between them)
			const bool bTwoH = bRet && S.Net >= 0.5f;
			const FVector D1 = F.Fix1ShownNow - RawFix1;
			const FVector D = bTwoH ? D1 : F.FixShownNow - RawFix;
			S.Hand[0] += D;
			S.Hand[1] += D1;
			for (int32 h = 0; h < 2; ++h)
			{
				S.Hand[h].Z = FMath::Max(S.Hand[h].Z, 5.3);     // (never below the sand, as Joints keeps them)
			}
			if (!S.bShieldDropped)
			{
				// the board turned about the shoulders' right by what the shown swing differs from the fight's (Joints:
				// the tilt less the swing, a turn about Rs)
				const float Phi = RawSwing - F.SwingShownNow;
				if (FMath::Abs(Phi) > 1e-5f)
				{
					const FQuat Q(S.Rs.GetSafeNormal(), Phi);
					S.ShieldF = Q.RotateVector(S.ShieldF).GetSafeNormal();
					S.ShieldU = Q.RotateVector(S.ShieldU).GetSafeNormal();
					S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
				}
				S.ShieldC = S.Hand[0] + S.ShieldF * GripBack;
			}
		}
	}
	F.ShieldOffNow = FVector::ZeroVector;
	F.ShieldTurnNow = FQuat::Identity;
	AppealBoard();
	// (the fists' jerks smoothed first, on the pose as the fight gives it; what is settled below is added to that)
	Smooth0();
	if (!S.bShieldDropped && BoardOf(K, Bd))
	{
		constexpr float OwnM = 1.0f;
		const float Reach = 29.0f + 27.0f - 0.5f;
		const bool bDown = F.Balance >= EBalance::Falling;
		bool bMoved = false;
		// (the board where the fist is: Joints places it before the arm's reach has drawn the fist back)
		ReBend(0);
		S.ShieldC = S.Hand[0] + S.ShieldF.GetSafeNormal() * GripBack;
		// his body as the board must clear it: the solve's capsules, and the head, crest, chest and sword arm again a
		// little further back, where the drawn body carries them (its spine leans less: measured 7 to 9 cm behind)
		FShape X;
		BuildShape(S, X);
		TArray<FCap, TInlineAllocator<24>> Body;
		for (const FCap& C : X.Caps)
		{
			if (C.Part == PUpperL || C.Part == PForeL || C.Part == PFistL || C.Part == PBoss || C.Part == PWeapon)
			{
				continue;     // the arm that holds it, its boss, and his weapon (which the fight keeps off it)
			}
			// (the head, helmet and trunk kept a centimetre further off: the user's first note)
			// (and lying, his legs a good deal further: the drawn knee can fall some way from the solve's)
			const bool bLeg = C.Part == PThighL || C.Part == PThighR || C.Part == PShinL || C.Part == PShinR;
			const float R = C.R + (C.Part == PHead || C.Part == PCrest || C.Part == PTrunk || C.Part == PChest ? 1.0f : 0.0f) + (bDown && bLeg ? 6.0f : 0.0f);
			Body.Add({C.A, C.B, R, C.Part});
			if (C.Part == PHead || C.Part == PCrest || C.Part == PChest || C.Part == PUpperR || C.Part == PTrunk)
			{
				const FVector Back = -S.Fs * (C.Part == PUpperR ? 8.0f : 7.5f);
				Body.Add({C.Part == PTrunk ? C.A : C.A + Back, C.B + Back, R, C.Part});
			}
		}
		// how far into the board the body goes with the board moved by Off: the sum over the parts, and the worst
		// how far into the board the body goes with the board moved by Off and turned by Q about the fist: the sum
		// over the parts, and the worst
		const FVector Grip = S.Hand[0];
		auto Into = [&](const FVector& Off, const FQuat& Q, float& Worst, FVector& WN, FVector& WAt, float& WR)
		{
			float Sum = 0.0f;
			Worst = 1e9f;
			TArray<FSlab, TInlineAllocator<5>> Moved;
			for (FSlab Sl : X.Slabs)
			{
				Sl.C = Grip + Off + Q.RotateVector(Sl.C - Grip);
				Sl.X = Q.RotateVector(Sl.X); Sl.Y = Q.RotateVector(Sl.Y); Sl.Z = Q.RotateVector(Sl.Z);
				Moved.Add(Sl);
			}
			for (const FCap& C : Body)
			{
				float G = 1e9f;
				FVector N0 = FVector::UpVector, At0 = C.A;
				for (const FSlab& Sl : Moved)
				{
					FVector N, At;
					const float Gi = CapSlab(C, Sl, N, At);
					if (Gi < G)
					{
						G = Gi; N0 = N; At0 = At;
					}
				}
				Sum += FMath::Max(0.0f, OwnM - G);
				if (G < Worst)
				{
					Worst = G; WN = N0; WAt = At0; WR = C.R;
				}
			}
			return Sum;
		};
		const FVector Start = F.ShieldOffWas * Keep;
		const FQuat StartTurn = FQuat::Slerp(FQuat::Identity, F.ShieldTurnWas, Keep);
		FVector Total = Start;
		FQuat Turn = StartTurn;
		for (int32 Iter = 0; Iter < 8; ++Iter)
		{
			float Worst, WR;
			FVector WN, WAt;
			const float Now = Into(Total, Turn, Worst, WN, WAt, WR);
			if (Worst >= OwnM)
			{
				break;
			}
			// the ways off: straight out of the worst contact, forward along the face's normal, slid along the face past
			// one of its edges, or the board turned in the fist (tipped, swung or spun); each scored by what is left
			// inside and how far it goes, the fist kept within the arm's reach
			const FVector Fb = Turn.RotateVector(S.ShieldF.GetSafeNormal()), Ub = Turn.RotateVector(S.ShieldU.GetSafeNormal());
			const FVector Rb = FVector::CrossProduct(Ub, Fb).GetSafeNormal();
			const float Depth = OwnM - Worst + 0.25f;
			const FVector L = WAt - (Grip + Total + Turn.RotateVector(S.ShieldC - Grip));
			const float Z = float(L | Ub), Y = float(L | Rb);
			const float EdgeZ = Bd.H + 1.0f + WR + OwnM + 0.25f, EdgeY = Bd.W + 0.5f + WR + OwnM + 0.25f;
			const FVector Cand[6] = {-WN * Depth, Fb * Depth, Ub * (Z - EdgeZ), Ub * (Z + EdgeZ), Rb * (Y - EdgeY), Rb * (Y + EdgeY)};
			float BestScore = Now * 4.0f;
			FVector BestV = FVector::ZeroVector;
			FQuat BestQ = FQuat::Identity;
			auto Try = [&](const FVector& V0, const FQuat& Q0, float Cost)
			{
				// (the fist goes no further than the arm reaches: the move as the arm can make it)
				FVector T = Total + V0;
				const FVector D = S.Hand[0] + T - S.Sh[0];
				if (D.Size() > Reach)
				{
					T = S.Sh[0] + D.GetSafeNormal() * Reach - S.Hand[0];
				}
				const FQuat Q = Q0 * Turn;
				float W2, R2;
				FVector N2, A2;
				const float Left = Into(T, Q, W2, N2, A2, R2);
				// (a man down has it slid off his legs rather than lifted over them)
				const float Lift = bDown ? FMath::Max(0.0f, float(T.Z)) : 0.0f;
				// (nor raised over his head: the fist kept below a hand's breadth above the shoulder where it can be)
				const float High = FMath::Max(0.0f, float(S.Hand[0].Z + T.Z - S.Sh[0].Z) - 10.0f);
				// (and how far from where it was shown last tick: what is shown does not jump)
				const float Score = Left * 4.0f + float((T - Total).Size()) * 0.15f + Lift * 0.5f + High * 1.5f + Cost
					+ FMath::Max(0.0f, float((T - F.ShieldOffWas).Size()) - MaxStep) * 2.0f;
				if (Score < BestScore)
				{
					BestScore = Score;
					BestV = T - Total;
					BestQ = Q0;
				}
			};
			for (const FVector& V0 : Cand)
			{
				if (V0.Size() <= 60.0f)
				{
					Try(V0, FQuat::Identity, 0.0f);
				}
			}
			for (const FVector& Ax : {Rb, Fb, Ub})
			{
				for (float Deg : {-25.0f, -12.0f, 12.0f, 25.0f})
				{
					Try(FVector::ZeroVector, FQuat(Ax, FMath::DegreesToRadians(Deg)), FMath::Abs(Deg) * 0.35f);
				}
			}
			if (BestV.SizeSquared() < 1e-4f && BestQ.Equals(FQuat::Identity, 1e-5f))
			{
				break;
			}
			Total += BestV;
			Turn = BestQ * Turn;
		}
		// (this is where the board should be; what is shown is brought there by the filter below, not in one jump)
		F.ShieldOffNow = Total;
		F.ShieldTurnNow = Turn;
		S.ShieldF = Turn.RotateVector(S.ShieldF);
		S.ShieldU = Turn.RotateVector(S.ShieldU);
		S.ShieldR = Turn.RotateVector(S.ShieldR);
		S.Hand[0] += Total;
		S.ShieldC = Grip + Total + Turn.RotateVector(S.ShieldC - Grip);
		bMoved = true;
		if (bMoved)
		{
			ReBend(0);
			S.ShieldC = S.Hand[0] + S.ShieldF.GetSafeNormal() * GripBack;
			// (and still clear of the sand)
			const FVector Fb = S.ShieldF.GetSafeNormal(), Ub = S.ShieldU.GetSafeNormal(), Rb = FVector::CrossProduct(Ub, Fb).GetSafeNormal();
			const float Low = -FMath::Abs(float(Rb.Z)) * (Bd.W + 0.5f) - FMath::Abs(float(Ub.Z)) * (Bd.H + 1.0f)
				+ FMath::Min(float(Fb.Z) * 0.5f, float(Fb.Z) * (-Bd.Sag - Bd.Thick - 0.5f));
			const float Boss = float(Fb.Z) * Bd.BossF - Bd.BossR;
			const float Below = 0.5f - (float(S.ShieldC.Z) + FMath::Min(Low, Boss));
			if (Below > 0.0f)
			{
				S.Hand[0].Z += Below;
				S.ShieldC.Z += Below;
				ReBend(0);
			}
		}
	}
	// The shield fist and the board as shown: the settled pose above is where they should be, and the shown pose follows
	// it critically damped (50 ms), in the frame of his chest (so his own turning and falling pass straight through),
	// the fist's place from the shoulder and the board's turn alike. Before (film 4) each tick took the settling's
	// answer as it came, and its answers flip between ways off his body (out, along, turned 12 or 25 degrees) from
	// tick to tick: the board shook. Laid down, the board stays where it lies, but the filter keeps following it, so
	// that it is taken up again without a jump.
	if (bHasBoard)
	{
		auto Damp = [](float X, float V, float Target, float Dt, float Smooth, float& OutV)
		{
			const float W = 2.0f / Smooth, E = FMath::Exp(-W * Dt), D = X - Target, Tmp = (V + W * D) * Dt;
			OutV = (V - W * Tmp) * E;
			return Target + (D + Tmp) * E;
		};
		constexpr float BoardSmooth = 0.05f;
		const FQuat Bq = FRotationMatrix::MakeFromZY(S.Spine, S.Rs).ToQuat();
		const FVector HandT = Bq.UnrotateVector(S.Hand[0] - S.Sh[0]);
		FQuat RotT = Bq.Inverse() * FRotationMatrix::MakeFromXZ(S.ShieldF, S.ShieldU).ToQuat();
		if (!F.bBoardShownInit || F.SettleDt <= 0.0f)
		{
			if (!F.bBoardShownInit)
			{
				F.BoardHandWas = HandT;
				F.BoardHandVelWas = FVector::ZeroVector;
				F.BoardRotWas = RotT;
				F.BoardRotVelWas = FVector::ZeroVector;
				F.bBoardShownInit = true;
			}
			F.BoardHandNow = F.BoardHandWas;
			F.BoardHandVelNow = F.BoardHandVelWas;
			F.BoardRotNow = F.BoardRotWas;
			F.BoardRotVelNow = F.BoardRotVelWas;
		}
		else
		{
			for (int32 c = 0; c < 3; ++c)
			{
				float V;
				F.BoardHandNow[c] = Damp(float(F.BoardHandWas[c]), float(F.BoardHandVelWas[c]), float(HandT[c]), F.SettleDt, BoardSmooth, V);
				F.BoardHandVelNow[c] = V;
			}
			// (the turn as the rotation from the target to what was shown, damped to nothing)
			FQuat Was = F.BoardRotWas;
			if ((Was | RotT) < 0.0f)
			{
				Was = -Was;
			}
			const FVector Off = (Was * RotT.Inverse()).GetNormalized().ToRotationVector();
			FVector OffNow, VelNow;
			for (int32 c = 0; c < 3; ++c)
			{
				float V;
				OffNow[c] = Damp(float(Off[c]), float(F.BoardRotVelWas[c]), 0.0f, F.SettleDt, BoardSmooth, V);
				VelNow[c] = V;
			}
			F.BoardRotNow = (FQuat::MakeFromRotationVector(OffNow) * RotT).GetNormalized();
			F.BoardRotVelNow = VelNow;
			// (taken up again after an appeal: the carry above has the fist go down to where the board lies, and what
			// is shown must be exactly there when he takes it up, or it jumps; laid down, see below)
			if (S.Appeal > 0.2f && S.Appeal < 0.6f && F.Appeal.Target < 0.5f)
			{
				const float Snap = S.bShieldDropped ? 1.0f : FMath::SmoothStep(0.2f, 0.36f, S.Appeal);
				F.BoardHandNow = FMath::Lerp(F.BoardHandNow, HandT, Snap);
				F.BoardHandVelNow *= 1.0f - Snap;
				F.BoardRotNow = FQuat::Slerp(F.BoardRotNow, RotT, Snap).GetNormalized();
				F.BoardRotVelNow *= 1.0f - Snap;
			}
		}
		S.Hand[0] = S.Sh[0] + Bq.RotateVector(F.BoardHandNow);
		if (!S.bShieldDropped)
		{
			const FQuat Qw = Bq * F.BoardRotNow;
			S.ShieldF = Qw.GetAxisX();
			S.ShieldU = Qw.GetAxisZ();
			S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
			ReBend(0);
			S.ShieldC = S.Hand[0] + S.ShieldF * GripBack;
			// what lags behind may not come into his head, helmet, trunk or legs: pushed straight out of the worst
			// contact (a pose's continuous function, it adds no flicker of its own; it is not fed back into the filter)
			for (int32 Iter = 0; Iter < 3; ++Iter)
			{
				FShape X;
				BuildShape(S, X);
				float Worst = 0.0f;
				FVector WN = FVector::ZeroVector;
				for (const FCap& C0 : X.Caps)
				{
					const bool bLegPart = C0.Part == PThighL || C0.Part == PThighR || C0.Part == PShinL || C0.Part == PShinR;
					const bool bArmPart = C0.Part == PUpperR || C0.Part == PForeR || C0.Part == PFistR;
					const bool bHeadPart = C0.Part == PHead || C0.Part == PCrest;
					if (!bHeadPart && C0.Part != PTrunk && C0.Part != PChest && !bLegPart && !bArmPart)
					{
						continue;
					}
					// (with a margin for the drawn body, which the bones' turn limit and reach keep a little off the
					// arena's: the most for the head, and again where the drawn body carries the head, helmet and chest;
					// the legs and the weapon arm once)
					const FVector Back = -S.Fs * 7.5f;
					const float R = C0.R + (bHeadPart ? 2.5f : bArmPart ? 0.5f : 1.0f);
					const bool bOnce = bLegPart || bArmPart;
					const FCap Cs2[2] = {{C0.A, C0.B, R, C0.Part}, {C0.Part == PTrunk ? C0.A : C0.A + Back, C0.B + Back, R, C0.Part}};
					for (int32 c = 0; c < (bOnce ? 1 : 2); ++c)
					{
						const FCap& C = Cs2[c];
						for (const FSlab& Sl : X.Slabs)
						{
							FVector N, At;
							const float G = CapSlab(C, Sl, N, At);
							if (G < Worst)
							{
								Worst = G;
								WN = N;
							}
						}
					}
				}
				if (Worst >= 0.0f || WN.IsNearlyZero())
				{
					break;
				}
				S.Hand[0] += -WN * (-Worst + 0.1f);
				ReBend(0);
				S.ShieldC = S.Hand[0] + S.ShieldF * GripBack;
			}
			F.HeldCNow = S.ShieldC;
			F.HeldQNow = FRotationMatrix::MakeFromXZ(S.ShieldF, S.ShieldU).ToQuat();
			F.LieCNow = F.LieCWas;
			F.LieQNow = F.LieQWas;
			// taken up again after an appeal: his fist does not reach down to where it lies, so it comes up from there
			// into his fist over the next few ticks (as the appeal goes on from 0.38 to 0.22), shown as not yet held
			if (F.Appeal.Target < 0.5f && S.Appeal > 0.22f && S.Appeal < 0.45f && !F.LieCWas.IsNearlyZero())
			{
				const float Rise = FMath::SmoothStep(0.22f, 0.38f, S.Appeal);
				const FQuat Q = FQuat::Slerp(F.HeldQNow, F.LieQWas, Rise).GetNormalized();
				S.ShieldC = FMath::Lerp(F.HeldCNow, F.LieCWas, Rise);
				S.ShieldF = Q.GetAxisX();
				S.ShieldU = Q.GetAxisZ();
				S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
				S.bShieldDropped = true;
			}
		}
		else
		{
			ReBend(0);
			// laid down for an appeal: let go where it was last shown in his fist, it goes down to where it lies over the
			// next few ticks (as the appeal goes on from 0.4 to 0.55), rather than jumping there in one
			F.HeldCNow = F.HeldCWas;
			F.HeldQNow = F.HeldQWas;
			if (F.Appeal.Target >= 0.5f && !F.HeldCWas.IsNearlyZero())
			{
				const float Dn = FMath::SmoothStep(0.4f, 0.55f, S.Appeal);
				const FQuat Lie = FRotationMatrix::MakeFromXZ(S.ShieldF, S.ShieldU).ToQuat();
				const FQuat Q = FQuat::Slerp(F.HeldQWas, Lie, Dn).GetNormalized();
				S.ShieldC = FMath::Lerp(F.HeldCWas, S.ShieldC, Dn);
				S.ShieldF = Q.GetAxisX();
				S.ShieldU = Q.GetAxisZ();
				S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
			}
			F.LieCNow = S.ShieldC;
			F.LieQNow = FRotationMatrix::MakeFromXZ(S.ShieldF, S.ShieldU).ToQuat();
		}
	}
	// his weapon out of the other man (as he is shown: his own shield settled too)
	if (!bAgainstOther || !Figures.IsValidIndex(F.Opp) || FVector2D::Distance(F.Body, Figures[F.Opp].Body) > 420.0f)
	{
		if (bAgainstOther)
		{
			F.WeaponOffNow = FVector::ZeroVector;
		}
		Final();
		return;
	}
	// (the other man as he is shown; what that leaves of his own record for the next tick is put back as it was)
	const FFigure& O = Figures[F.Opp];
	FSkel OS;
	Joints(O, OS);
	{
		const float Clk = O.SettleClock;
		const FVector SO = O.ShieldOffNow, WO = O.WeaponOffNow, H0 = O.HandNow[0], H1 = O.HandNow[1], BC = O.BoardCNow, Q0 = O.OutNow[0], Q1 = O.OutNow[1];
		const FQuat ST = O.ShieldTurnNow, BQ = O.BoardNow;
		const bool bBW = O.bBoardWas;
		const FVector Fx1N = O.Fix1ShownNow, Fv1N = O.Fix1VelNow;
		const FVector FxN = O.FixShownNow, FvN = O.FixVelNow, BhN = O.BoardHandNow, BhvN = O.BoardHandVelNow, BrvN = O.BoardRotVelNow;
		const FQuat BrN = O.BoardRotNow, HqN = O.HeldQNow, LqN = O.LieQNow;
		const FVector HcN = O.HeldCNow, LcN = O.LieCNow;
		const float SwN = O.SwingShownNow, SvN = O.SwingVelNow;
		Settle(O, OS, false);
		if (Clk == Clock)
		{
			O.Fix1ShownNow = Fx1N;
			O.Fix1VelNow = Fv1N;
			O.FixShownNow = FxN;
			O.FixVelNow = FvN;
			O.SwingShownNow = SwN;
			O.SwingVelNow = SvN;
			O.BoardHandNow = BhN;
			O.BoardHandVelNow = BhvN;
			O.BoardRotNow = BrN;
			O.BoardRotVelNow = BrvN;
			O.HeldCNow = HcN;
			O.HeldQNow = HqN;
			O.LieCNow = LcN;
			O.LieQNow = LqN;
			O.ShieldOffNow = SO;
			O.WeaponOffNow = WO;
			O.HandNow[0] = H0;
			O.HandNow[1] = H1;
			O.BoardCNow = BC;
			O.ShieldTurnNow = ST;
			O.BoardNow = BQ;
			O.bBoardWas = bBW;
			O.OutNow[0] = Q0;
			O.OutNow[1] = Q1;
		}
	}
	FShape XO;
	BuildShape(OS, XO);
	// his board out of the other man's (as that one is shown): each man's own settling moves his half of the way
	if (bHasBoard && !S.bShieldDropped && !XO.Slabs.IsEmpty())
	{
		for (int32 Iter = 0; Iter < 2; ++Iter)
		{
			FShape XS;
			BuildShape(S, XS);
			TArray<FContact, TInlineAllocator<16>> Cs;
			Contacts(XS, XO, 0.5f, [](int32 A, int32 B) { return IsShieldPart(A) && IsShieldPart(B); }, Cs);
			float Worst = 0.5f;
			FVector WN = FVector::ZeroVector;
			for (const FContact& C : Cs)
			{
				if (C.Gap < Worst)
				{
					Worst = C.Gap;
					WN = C.N;
				}
			}
			if (WN.IsNearlyZero())
			{
				break;
			}
			S.Hand[0] += WN * (0.5f * (0.5f - Worst) + 0.05f);
			ReBend(0);
			S.ShieldC = S.Hand[0] + S.ShieldF.GetSafeNormal() * GripBack;
		}
	}
	const bool bTwo = bRet && S.Net >= 0.5f;
	const int32 h = bRet && !bTwo ? 0 : 1;
	// how far his weapon is inside the other man with its hand (both hands, the trident in both) moved by V: the sum,
	// and the worst contact's gap and normal
	auto WeaponInto = [&](const FVector& V, float& Worst, FVector& WN) -> float
	{
		FSkel T = S;
		T.Hand[h] += V;
		if (bTwo)
		{
			T.Hand[0] += V;
		}
		FShape X;
		BuildShape(T, X);
		// (gaps counted from a margin: 0.8 cm off a body, 2.5 off a board, which the drawn blade, turning a little
		// behind the fist, can close; Worst is the gap less its margin)
		float Sum = 0.0f;
		Worst = 1e9f;
		FVector N, At;
		for (const FCap& W : X.Caps)
		{
			if (W.Part != PWeapon)
			{
				continue;
			}
			auto Take = [&](float G, float M)
			{
				Sum += FMath::Max(0.0f, M - G);
				if (G - M < Worst)
				{
					Worst = G - M;
					WN = N;
				}
			};
			for (const FCap& C : XO.Caps)
			{
				if (C.Part != PWeapon)
				{
					Take(CapCap(W, C, N, At), C.Part == PBoss ? 2.5f : 0.8f);
				}
			}
			for (const FSlab& Sl : XO.Slabs)
			{
				Take(CapSlab(W, Sl, N, At), 2.5f);
			}
		}
		return Sum;
	};
	FVector Total = F.WeaponOffWas * Keep;
	for (int32 Iter = 0; Iter < 5; ++Iter)
	{
		float Worst;
		FVector WN = FVector::UpVector;
		const float Now = WeaponInto(Total, Worst, WN);
		if (Worst >= 0.0f)
		{
			break;
		}
		// drawn back along itself (the hand can always come back), pushed on along it, or moved straight out: whichever
		// leaves the least inside him, the least far
		const FVector Bl = bTwo ? (S.Hand[0] - S.Hand[1]).GetSafeNormal() : S.Blade;
		const float Need = -Worst + 0.2f;
		const float Along = FMath::Max(float(FMath::Abs(Bl | WN)), 0.25f);
		const FVector Cand[4] = {-Bl * FMath::Min(Need / Along, 35.0f), -Bl * FMath::Min(2.0f * Need / Along, 35.0f), Bl * FMath::Min(Need / Along, 20.0f), WN * Need};
		float Best = Now * 4.0f;
		FVector BestV = FVector::ZeroVector;
		for (const FVector& V : Cand)
		{
			float W2;
			FVector N2;
			const float Score = WeaponInto(Total + V, W2, N2) * 4.0f + float(V.Size()) * 0.1f
				+ FMath::Max(0.0f, float((Total + V - F.WeaponOffWas).Size()) - MaxStep) * 2.0f;
			if (Score < Best)
			{
				Best = Score;
				BestV = V;
			}
		}
		if (BestV.IsNearlyZero())
		{
			break;
		}
		Total += BestV;
	}
	// (as the board: at most 20 cm on from last tick's, unless held to that the blade would be in him)
	{
		const FVector T = F.WeaponOffWas + (Total - F.WeaponOffWas).GetClampedToMaxSize(20.0f);
		float W0, W1;
		FVector N0, N1;
		const float Free = WeaponInto(Total, W0, N0);
		Total = WeaponInto(T, W1, N1) <= Free + 0.5f ? T : Total;
	}
	F.WeaponOffNow = Total;
	S.Hand[h] += Total;
	if (bTwo)
	{
		S.Hand[0] += Total;
	}
	Final();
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
		F.bStride = false;
		F.Travel = 0.0f;
		F.Carry.Set(0.0f);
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

bool AColosseumArena::IsLandingBlow(int32 Fig) const
{
	for (const FBout& B : Bouts)
	{
		if (B.A == Fig || B.B == Fig)
		{
			return B.Phase == EPhase::Attack && B.bWillHit && (B.Attacker == 0 ? B.A : B.B) == Fig;
		}
	}
	return false;
}

uint32 AColosseumArena::GetFightKey(int32 Fig) const
{
	for (int32 b = 0; b < Bouts.Num(); ++b)
	{
		if (Bouts[b].A == Fig || Bouts[b].B == Fig)
		{
			return FightKeys.IsValidIndex(b) ? FightKeys[b] : 0u;
		}
	}
	return 0u;
}

void AColosseumArena::AddFightKey(int32 Bout, const FString& What) const
{
	if (Bout < 0)
	{
		return;
	}
	if (FightKeys.Num() <= Bout)
	{
		FightKeys.SetNumZeroed(Bout + 1);
	}
	const FTCHARToUTF8 Utf(*What);
	FightKeys[Bout] = FCrc::MemCrc32(Utf.Get(), Utf.Length(), FightKeys[Bout]);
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
	if (bSaluteRaised && RaisedAt >= 0.0f)
	{
		// the crowd, quiet through the shout, roars back as it ends; after the call the weapons come down then (at
		// once if the shout is over)
		if (!bPumped && Clock >= RoarTime())
		{
			// at once to its height, held four seconds, then dying away as after any roar
			bPumped = true;
			bHush = false;
			++SaluteRoars;
			Excitement = 1.0f;
			RoarHold = Clock + 4.0f;
			WaveStrength = 0.8f;
			WaveAngle = UE_HALF_PI;
		}
		if (LowerAt >= 0.0f && Clock >= FMath::Max(LowerAt, RoarTime()))
		{
			bSaluteRaised = false;
			LowerAt = -1.0f;
			LoweredAt = Clock;
			UE_LOG(LogTemp, Display, TEXT("Colosseum: salute lowered at %.2f s (raised at %.2f, shout to %.2f)"), Clock, RaisedAt, VoicesEnd);
		}
	}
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
	// a weapon struck from a hand this tick leaves it from where the fist is now
	for (FFigure& F : Figures)
	{
		if (F.bThrowWeapon)
		{
			LaunchWeapon(F);
		}
	}
	// nothing of one man through the other, or through his own shield; a blade stopped where it meets
	{
		const double T0 = FPlatformTime::Seconds();
		for (FBout& B : Bouts)
		{
			SolveContact(B, Dt);
		}
		SolveTime += (float(FPlatformTime::Seconds() - T0) * 1000.0f - SolveTime) * 0.02f;
		static const bool bSolveLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumRunLog"));
		if (bSolveLog || FMath::FloorToInt(Clock / 10.0f) != FMath::FloorToInt((Clock - Dt) / 10.0f))
		{
			UE_LOG(LogTemp, Display, TEXT("Colosseum: contact solve %.3f ms a tick (running mean)"), SolveTime);
		}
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
	// -ColosseumRunLog also writes every figure every frame (FigLog): where he stands and is going, and each foot's
	// ball, pitch, progress through its step, knee and ankle, for checking that planted feet and knees are still in the
	// line and that the walk and the jog to their places keep their cadence
	if (bRunLog)
	{
		for (int32 i = 0; i < Figures.Num(); ++i)
		{
			const FFigure& F = Figures[i];
			FSkel S;
			Joints(F, S);
			{
				// (and the pose before the settling, RawLog: what the fight gives, for telling its own jerks from the
				// settling's)
				FString Raw = FString::Printf(TEXT("RawLog t=%.3f fig %d"), Clock, i);
				const TPair<const TCHAR*, FVector> RawJ[] = {{TEXT("h0"), S.Hand[0]}, {TEXT("h1"), S.Hand[1]}, {TEXT("e0"), S.Elbow[0]}, {TEXT("e1"), S.Elbow[1]},
					{TEXT("s0"), S.Sh[0]}, {TEXT("sc"), S.ShieldC}, {TEXT("sf"), S.ShieldF}, {TEXT("su"), S.ShieldU}, {TEXT("bl"), S.Blade}, {TEXT("pv"), S.Pelvis}};
				for (const TPair<const TCHAR*, FVector>& Pt : RawJ)
				{
					Raw += FString::Printf(TEXT(" %s %.2f %.2f %.2f"), Pt.Key, Pt.Value.X, Pt.Value.Y, Pt.Value.Z);
				}
				Raw += FString::Printf(TEXT(" jolt %.2f beat %.2f aim %.2f fix %.2f %.2f swing %.3f grab %.2f"), F.Jolt.Value, F.BeatW, F.AimW, F.HandFix[0].Size(), F.HandFix[1].Size(), F.ShieldSwing, F.Shown.Grab);
				const FVector JoltV = F.JoltDir * F.Jolt.Value, BeatV = F.BeatVec * F.BeatW;
				Raw += FString::Printf(TEXT(" pl %.2f %.2f %.2f pr %.2f %.2f %.2f hf0 %.2f %.2f %.2f hf1 %.2f %.2f %.2f jv %.2f %.2f %.2f bv %.2f %.2f %.2f ah %.2f %.2f %.2f tilt %.2f lean %.2f lf %.2f bd %.2f %.2f"),
					F.Shown.L.X, F.Shown.L.Y, F.Shown.L.Z, F.Shown.R.X, F.Shown.R.Y, F.Shown.R.Z, F.HandFix[0].X, F.HandFix[0].Y, F.HandFix[0].Z, F.HandFix[1].X, F.HandFix[1].Y, F.HandFix[1].Z,
					JoltV.X, JoltV.Y, JoltV.Z, BeatV.X, BeatV.Y, BeatV.Z, F.AimHand.X, F.AimHand.Y, F.AimHand.Z, F.Shown.Tilt, F.Shown.Lean, F.Shown.LeftFwd, F.Body.X, F.Body.Y);
				UE_LOG(LogTemp, Display, TEXT("%s"), *Raw);
			}
			Settle(F, S);     // (as shown)
			FString Line = FString::Printf(TEXT("FigLog t=%.3f fig %d ph %d sal %.3f live %.3f gait %d trav %d pos %.2f %.2f yaw %.2f vel %.2f %.2f body %.2f %.2f pz %.3f lean %.2f"), Clock, i,
				int32(Bouts[F.Bout].Phase), F.Salute.Value, F.Live, int32(F.bGait), int32(F.bStride), F.Pos.X, F.Pos.Y, F.Yaw, F.Vel.X, F.Vel.Y, F.Body.X, F.Body.Y, S.Pelvis.Z, F.Shown.Lean);
			for (int32 s = 0; s < 2; ++s)
			{
				const FFoot& Ft = F.Feet[s];
				Line += FString::Printf(TEXT(" f%d b %.3f %.3f %.3f pitch %.2f u %.3f k %d pl %d kn %.3f %.3f %.3f an %.3f %.3f %.3f"), s, S.Ball[s].X, S.Ball[s].Y, S.Ball[s].Z, S.FootPitch[s], Ft.U,
					int32(Ft.Kind), int32(S.Planted[s]), S.Knee[s].X, S.Knee[s].Y, S.Knee[s].Z, S.Ankle[s].X, S.Ankle[s].Y, S.Ankle[s].Z);
			}
			UE_LOG(LogTemp, Display, TEXT("%s"), *Line);
			// and his arms and kit (ArmLog): the hands, elbows and shoulders, the shield's middle and frame, the
			// weapon's direction, the neck and the head's up, for checking that no shield or weapon passes through a
			// body and that no joint snaps
			FString Arm = FString::Printf(TEXT("ArmLog t=%.3f fig %d kind %d"), Clock, i, int32(F.Kind));
			const TPair<const TCHAR*, FVector> Points[] = {{TEXT("hl"), S.Hand[0]}, {TEXT("hr"), S.Hand[1]}, {TEXT("el"), S.Elbow[0]}, {TEXT("er"), S.Elbow[1]},
				{TEXT("sl"), S.Sh[0]}, {TEXT("sr"), S.Sh[1]}, {TEXT("sc"), S.ShieldC}, {TEXT("su"), S.ShieldU}, {TEXT("sx"), S.ShieldR}, {TEXT("sf"), S.ShieldF},
				{TEXT("bl"), S.Blade}, {TEXT("nk"), S.Neck}, {TEXT("hu"), S.HeadUp}, {TEXT("pv"), S.Pelvis}};
			for (const TPair<const TCHAR*, FVector>& Pt : Points)
			{
				Arm += FString::Printf(TEXT(" %s %.2f %.2f %.2f"), Pt.Key, Pt.Value.X, Pt.Value.Y, Pt.Value.Z);
			}
			UE_LOG(LogTemp, Display, TEXT("%s"), *Arm);
			// and every joint the contact solve builds his shape from (SkelLog), for measuring the clearances apart from it
			FString Sk = FString::Printf(TEXT("SkelLog t=%.3f fig %d kind %d drop %d net %.2f bal %d app %.3f"), Clock, i, int32(F.Kind), int32(S.bShieldDropped), S.Net, int32(F.Balance), S.Appeal);
			const TPair<const TCHAR*, FVector> Joint[] = {{TEXT("hd"), S.Head}, {TEXT("hu"), S.HeadUp}, {TEXT("fs"), S.Fs}, {TEXT("rs"), S.Rs}, {TEXT("pv"), S.Pelvis},
				{TEXT("ch"), S.Chest}, {TEXT("sp"), S.Spine}, {TEXT("s0"), S.Sh[0]}, {TEXT("s1"), S.Sh[1]}, {TEXT("e0"), S.Elbow[0]}, {TEXT("e1"), S.Elbow[1]},
				{TEXT("h0"), S.Hand[0]}, {TEXT("h1"), S.Hand[1]}, {TEXT("p0"), S.Hip[0]}, {TEXT("p1"), S.Hip[1]}, {TEXT("k0"), S.Knee[0]}, {TEXT("k1"), S.Knee[1]},
				{TEXT("a0"), S.Ankle[0]}, {TEXT("a1"), S.Ankle[1]}, {TEXT("t0"), S.Toe[0]}, {TEXT("t1"), S.Toe[1]}, {TEXT("bl"), S.Blade}, {TEXT("be"), S.BladeEdge},
				{TEXT("sc"), S.ShieldC}, {TEXT("su"), S.ShieldU}, {TEXT("sf"), S.ShieldF}, {TEXT("yf"), S.Fw}, {TEXT("yr"), S.Rt}};
			for (const TPair<const TCHAR*, FVector>& Pt : Joint)
			{
				Sk += FString::Printf(TEXT(" %s %.2f %.2f %.2f"), Pt.Key, Pt.Value.X, Pt.Value.Y, Pt.Value.Z);
			}
			Sk += FString::Printf(TEXT(" def %d kick %.2f loose %d wa %.2f %.2f %.2f ka %.2f %.2f %.2f bw %.2f %.2f %.2f"), F.Defeat, F.Shown.Kick, int32(S.bWeaponLoose), S.WeaponAt.X, S.WeaponAt.Y, S.WeaponAt.Z,
				F.KickAt.X, F.KickAt.Y, F.KickAt.Z, F.BoardLow.X, F.BoardLow.Y, F.BoardLow.Z);
			UE_LOG(LogTemp, Display, TEXT("%s"), *Sk);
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
	// the crowd: excitement dies away over a few seconds; a wave runs round and fades. Hushed (the herald has called
	// the gladiators on, and they salute) it settles to a murmur over a second or two and no wave runs; a hush that
	// no salute follows ends after a minute and a half
	if (bHush)
	{
		Excitement += (0.12f - Excitement) * (1.0f - FMath::Exp(-Dt / 1.2f));
		WaveStrength *= FMath::Exp(-Dt / 0.8f);
		bHush = bSaluteRaised || Clock - HushAt < 90.0f;
	}
	if (Clock >= RoarHold)
	{
		Excitement = FMath::Max(0.1f, Excitement - Dt * Excitement * 0.15f);
	}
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
	// (What follows draws the mist, and with the living fighters no mist is shown. It is run all the same: Build
	// goes through Joints, which also keeps each figure's damped elbow and knee sides and its GrabPoint (where the
	// other man's hand takes hold) up to date before the bodies read them. Leaving it out was tried on 2026-12-16
	// and made the frame no shorter: 15.26 against 15.25 ms.)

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
