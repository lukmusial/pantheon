#include "GladiatorPhys.h"

#include "GhostGladiator.h"
#include "Components/BoxComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/SphereComponent.h"
#include "PhysicsEngine/PhysicsConstraintComponent.h"
#include "PhysicsEngine/PhysicsSettings.h"
#include "PhysicalMaterials/PhysicalMaterial.h"
#include "PhysicsControlComponent.h"
#include "PhysicsControlData.h"
#include "UObject/UnrealType.h"
#include "HAL/PlatformFileManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/MemoryReader.h"
#include "Serialization/MemoryWriter.h"

namespace GladPhys
{
	using EKind = AColosseumArena::EKind;
	using FSkel = AColosseumArena::FSkel;
	using R = UGladiatorPhysRig;

	enum class EShape : uint8 { Capsule, Sphere, Box };
	/** One shape of a body, where the pose puts it: a capsule (Ext: radius, radius, half height with its caps) along
	 * its Z, a sphere (Ext.X its radius) or a box (Ext its half extents). */
	struct FPart
	{
		EShape Shape = EShape::Sphere;
		FTransform T;
		FVector Ext = FVector::ZeroVector;
		bool bOwnKitOnly = false;   // (a welded shape that meets only the man's own board and weapon)
	};
	FPart OwnKitOnly(FPart P)
	{
		P.bOwnKitOnly = true;
		return P;
	}
	const FVector Up = FVector::UpVector;
	/** The margin the body's shapes are given over the arena's (cm): what the solver keeps clear is clear as drawn. */
	constexpr float Margin = 1.0f;
	/** And the board's and the blade's (cm): the drawn bones lie a centimetre or two off the arena's joints. */
	constexpr float KitMargin = 1.5f;

	FVector Perp(const FVector& V, const FVector& Axis)
	{
		return (V - Axis * FVector::DotProduct(V, Axis)).GetSafeNormal();
	}
	FPart Cap(const FVector& A, const FVector& B, float Rad, const FVector& Ref)
	{
		FVector Z = B - A;
		const float L = float(Z.Size());
		Z = L > 0.01f ? Z / L : Up;
		FVector X = Perp(Ref, Z);
		if (X.IsNearlyZero())
		{
			X = Perp(FMath::Abs(float(Z.Z)) < 0.9f ? Up : FVector::ForwardVector, Z);
		}
		FPart P;
		P.Shape = EShape::Capsule;
		P.T = FTransform(FRotationMatrix::MakeFromZX(Z, X).ToQuat(), (A + B) * 0.5);
		P.Ext = FVector(Rad, Rad, 0.5f * L + Rad);
		return P;
	}
	FQuat FrameXZ(const FVector& X, const FVector& Z)
	{
		const FVector Xn = X.GetSafeNormal();
		const FVector Zn = Perp(Z, Xn);
		if (Xn.IsNearlyZero() || Zn.IsNearlyZero())
		{
			return FQuat::Identity;
		}
		return FRotationMatrix::MakeFromXZ(Xn, Zn).ToQuat();
	}
	FPart Ball(const FVector& C, float Rad, const FQuat& Q)
	{
		FPart P;
		P.Shape = EShape::Sphere;
		P.T = FTransform(Q, C);
		P.Ext = FVector(Rad);
		return P;
	}
	FPart Slab(const FVector& C, const FQuat& Q, const FVector& H)
	{
		FPart P;
		P.Shape = EShape::Box;
		P.T = FTransform(Q, C);
		P.Ext = H;
		return P;
	}
	struct FBossDims { float F, W, Rad; };
	FBossDims BossOf(EKind K)
	{
		switch (K)
		{
		case EKind::Murmillo: case EKind::Secutor: return {3.5f, 4.0f, 5.0f};
		case EKind::Provocator: return {1.0f, 2.0f, 4.0f};
		case EKind::Thraex: return {1.5f, 1.5f, 3.0f};
		default: return {0.5f, 0.5f, 2.0f};
		}
	}
	/** The hand that holds the weapon: the net fighter holds the trident in his left until the net is cast (then in both,
	 * locked in the right), as the arena has it (WeaponHand). */
	int32 WeaponHandOf(const FSkel& S)
	{
		return S.Kind == EKind::Retiarius && S.Net < 0.5f ? 0 : 1;
	}
	/** The fist's frame: the shield fist's the board's, the weapon fist's the blade's. */
	FQuat FistQ(const FSkel& S, int32 s, bool bBoard)
	{
		if (s == 0 && bBoard && !S.bShieldDropped)
		{
			return FrameXZ(S.ShieldF, S.ShieldU);
		}
		if (s == WeaponHandOf(S))
		{
			return FrameXZ(S.Blade, S.BladeEdge);
		}
		return FrameXZ(S.Hand[s] - S.Elbow[s], Up);
	}

	/** Every shape of one body as posed (the first is the body's own; the rest are welded to it), after the arena's
	 * BuildShape. */
	void Parts(EKind K, const FSkel& S, const FVector* Wrist, int32 B, TArray<FPart>& Out)
	{
		Out.Reset();
		const FVector Fs = S.Fs.GetSafeNormal();
		float BW, BH, BSag, BTh;
		const bool bBoard = AColosseumArena::GetBoard(K, BW, BH, BSag, BTh);
		const bool bRet = K == EKind::Retiarius;
		switch (B)
		{
		case R::BTrunk:
		{
			Out.Add(Cap(S.Pelvis + S.Spine * 2.0f, S.Chest + S.Spine * 6.0f, 13.5f + Margin, Fs));
			const FVector ChestC = S.Chest + S.Spine * 6.0f;
			Out.Add(Cap(ChestC - S.Rs * 9.0f, ChestC + S.Rs * 9.0f, 10.5f + Margin, Fs));
			break;
		}
		case R::BHead:
		{
			const float HeadR = bRet ? 11.0f : K == EKind::Murmillo ? 14.5f : K == EKind::Thraex || K == EKind::Hoplomachus ? 13.5f : 12.5f;
			Out.Add(Cap(S.Head + S.HeadUp * 2.0f + Fs * 2.0f, S.Head + S.HeadUp * 9.0f + Fs * 1.0f, HeadR + Margin, Fs));
			// (and against his own board a little more: a board held high is kept off the helmet as drawn)
			Out.Add(OwnKitOnly(Cap(S.Head + S.HeadUp * 2.0f + Fs * 2.0f, S.Head + S.HeadUp * 9.0f + Fs * 1.0f, HeadR + Margin + 1.5f, Fs)));
			if (K == EKind::Murmillo || K == EKind::Thraex || K == EKind::Hoplomachus)
			{
				Out.Add(Cap(S.Head + S.HeadUp * 21.0f - Fs * 8.0f, S.Head + S.HeadUp * (K == EKind::Thraex ? 26.0f : 28.0f) + Fs * 6.0f, 3.5f + Margin, S.HeadUp));
			}
			break;
		}
		case R::BUpper0: case R::BUpper1:
		{
			const int32 s = B - R::BUpper0;
			const bool bManica = bRet ? s == 0 : s == 1;
			Out.Add(Cap(S.Sh[s], S.Elbow[s], (bManica ? 6.5f : 6.0f) + Margin, S.ArmSide[s]));
			break;
		}
		case R::BFore0: case R::BFore1:
		{
			const int32 s = B - R::BFore0;
			const bool bManica = bRet ? s == 0 : s == 1;
			// (to the wrist: the fist is its own body beyond it, turned at the wrist as drawn)
			Out.Add(Cap(S.Elbow[s], Wrist[s], (bManica ? 5.5f : 4.8f) + Margin, S.ArmSide[s]));
			break;
		}
		case R::BFist0: case R::BFist1:
		{
			const int32 s = B - R::BFist0;
			Out.Add(Ball(S.Hand[s], 4.8f + Margin, FistQ(S, s, bBoard)));
			// (the sword arm's wrist, to the fist, as thick as its forearm and a little more, against his own board only:
			// the forearm as drawn reaches the fist, and it is the sword arm that comes across his board)
			if (s == 1)
			{
				const bool bManica = !bRet;
				Out.Add(OwnKitOnly(Cap(Wrist[1], S.Hand[1], (bManica ? 5.5f : 4.8f) + Margin + 1.0f, S.ArmSide[1])));
			}
			break;
		}
		case R::BThigh0: case R::BThigh1:
		{
			const int32 s = B - R::BThigh0;
			const bool bQuilt = K == EKind::Thraex || K == EKind::Hoplomachus;
			Out.Add(Cap(S.Hip[s], S.Knee[s], (bQuilt ? 9.5f : 8.5f) + Margin, S.LegSide[s]));
			break;
		}
		case R::BShin0: case R::BShin1:
		{
			const int32 s = B - R::BShin0;
			Out.Add(Cap(S.Knee[s], S.Ankle[s], (bRet ? 5.8f : 6.8f) + Margin, S.LegSide[s]));
			break;
		}
		case R::BFoot0: case R::BFoot1:
		{
			// (its underside the drawn sole: 6.5 cm under the ankle bone, 1 cm under the ball's, as the ground is
			// measured; so a foot resting on the sand is drawn on it)
			const int32 s = B - R::BFoot0;
			Out.Add(Cap(S.Ankle[s] - Up * 3.5f, S.Ball[s] + Up * 2.0f, 3.0f, Up));
			break;
		}
		case R::BShield:
		{
			if (!bBoard)
			{
				break;
			}
			const FVector F = S.ShieldF.GetSafeNormal(), U = S.ShieldU.GetSafeNormal(), Rr = FVector::CrossProduct(U, F).GetSafeNormal();
			const FQuat Q = FrameXZ(F, U);
			auto Face = [&](float Y) { return -BSag * FMath::Square(Y / BW); };
			for (int32 i : {2, 0, 1, 3, 4})
			{
				const float Y0 = -BW + 2.0f * BW * i / 5.0f, Y1 = Y0 + 2.0f * BW / 5.0f;
				const float Front = FMath::Max(Face(Y0), Face(Y1)) + 0.5f + KitMargin;
				const float Back = FMath::Min(Face(Y0), Face(Y1)) - BTh - 0.5f - KitMargin;
				FVector C = S.ShieldC + F * (0.5f * (Front + Back)) + Rr * (0.5f * (Y0 + Y1));
				FVector H(0.5f * (Front - Back), 0.5f * (Y1 - Y0) + (i == 0 || i == 4 ? 0.5f : 0.0f), BH + 1.0f);
				if (i == 0 || i == 4)
				{
					C += Rr * (i == 0 ? -0.5f : 0.5f);
				}
				Out.Add(Slab(C, Q, H));
			}
			const FBossDims Bo = BossOf(K);
			Out.Add(Cap(S.ShieldC + F * Bo.F - Rr * Bo.W, S.ShieldC + F * Bo.F + Rr * Bo.W, Bo.Rad, F));
			break;
		}
		case R::BWeapon:
		{
			// (out of his hand, struck away: where it is, its grip at the arena's WeaponAt)
			const FVector Gp = S.bWeaponLoose ? S.WeaponAt : S.Hand[1];
			const FVector Bl = S.Blade.GetSafeNormal(), Edge = Perp(S.BladeEdge, Bl);
			if (K == EKind::Thraex)
			{
				auto P = [&](float X, float E) { return Gp + Bl * X + Edge * E; };
				Out.Add(Cap(P(6.0f, 0.0f), P(19.0f, 0.0f), 1.5f + KitMargin, Edge));
				Out.Add(Cap(P(19.0f, 0.0f), P(29.5f, 2.0f), 1.3f + KitMargin, Edge));
				Out.Add(Cap(P(29.5f, 2.0f), P(38.2f, 7.8f), 0.9f + KitMargin, Edge));
			}
			else if (bRet)
			{
				// the trident (the arena's): with the net, from its forward grip in the left fist, 60 cm up the shaft from
				// the rear grip; in both hands, from the right fist towards the left. Shaft, then the prongs
				const bool bTwo = S.Net >= 0.5f;
				const FVector Axis = bTwo ? (S.Hand[0] - S.Hand[1]).GetSafeNormal() : Bl;
				const FVector Origin = bTwo ? S.Hand[1] : S.Hand[0] - Axis * 60.0f;
				const FVector E2 = Perp(S.BladeEdge, Axis);
				Out.Add(Cap(Origin - Axis * 12.0f, Origin + Axis * 150.0f, 1.6f + KitMargin, E2));
				Out.Add(Cap(Origin + Axis * 152.0f, Origin + Axis * 171.0f, 4.0f + KitMargin, E2));
			}
			else if (K == EKind::Hoplomachus)
			{
				Out.Add(Cap(Gp - Bl * 65.0f, Gp + Bl * 107.0f, 1.4f + KitMargin, Edge));
				Out.Add(Cap(Gp + Bl * 107.0f, Gp + Bl * 130.0f, 2.0f + KitMargin, Edge));
			}
			else
			{
				Out.Add(Cap(Gp + Bl * 6.0f, Gp + Bl * 46.5f, 1.4f + KitMargin, Edge));
			}
			break;
		}
		default:
			break;
		}
	}

	/** Collision channels (the project names none of these): per man, his trunk and head, his arms and fists, his
	 * legs and feet, his kit; then the sand. */
	enum EGroup { GTrunk, GArms, GLegs, GKit };
	ECollisionChannel Channel(int32 Side, int32 Group)
	{
		return ECollisionChannel(int32(ECC_GameTraceChannel7) + Side * 4 + Group);
	}
	const ECollisionChannel SandChannel = ECC_GameTraceChannel15;
	int32 GroupOf(int32 B)
	{
		if (B == R::BTrunk || B == R::BHead)
		{
			return GTrunk;
		}
		if (B >= R::BUpper0 && B <= R::BFist1)
		{
			return GArms;
		}
		if (B >= R::BThigh0 && B <= R::BFoot1)
		{
			return GLegs;
		}
		return GKit;
	}
	/** The drives' strengths (Physics Control: the drive's natural frequency, Hz; critically damped). */
	float StrengthOf(int32 B)
	{
		switch (B)
		{
		case R::BTrunk: case R::BHead: return 6.0f;
		case R::BThigh0: case R::BThigh1: case R::BShin0: case R::BShin1: return 7.0f;
		case R::BFoot0: case R::BFoot1: return 9.0f;
		// (the shield's side a little softer: a board brought round in one tick is taken over two or three)
		case R::BUpper0: case R::BFore0: return 7.0f;
		case R::BFist0: case R::BShield: return 8.0f;
		case R::BUpper1: case R::BFore1: return 8.0f;
		default: return 10.0f;     // the weapon fist and the weapon
		}
	}
	FPhysicsControlData DataOf(int32 B, float Mult)
	{
		FPhysicsControlData D;
		D.bEnabled = true;
		D.LinearStrength = StrengthOf(B) * Mult;
		D.AngularStrength = StrengthOf(B) * Mult;
		D.LinearDampingRatio = 1.0f;
		D.AngularDampingRatio = 1.0f;
		D.LinearExtraDamping = 0.0f;
		D.AngularExtraDamping = 0.0f;
		D.MaxForce = 0.0f;
		D.MaxTorque = 0.0f;
		D.bUseSkeletalAnimation = false;
		D.bOnlyControlChildObject = true;
		return D;
	}
}

namespace GladPhys
{
	/** The recording's format and the rig it was made with: a recording of another is not replayed (bump it when the
	 * bodies, the joints, the drives or the target change). */
	constexpr uint32 RecMagic = 0x31525047u;    // "GPR1"
	/** The browser copies' format (tools/web_phys.py): the same ticks with 16-bit values, each the change from the tick before. */
	constexpr uint32 RecMagicQ16 = 0x32525047u; // "GPR2"
	constexpr int32 RigVersion = 14;
	/** How far this tick's target may lie off the recorded one (cm) before the recording is taken not to hold for it:
	 * beyond what interpolating between recorded ticks gives at another tick rate, well short of another fight. */
	constexpr float ReplayTolerance = 6.0f;
	float Param(const TCHAR* Name, float Default)
	{
		float V = Default;
		FParse::Value(FCommandLine::Get(), Name, V);
		return V;
	}
}

UGladiatorPhysRig::UGladiatorPhysRig()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PostPhysics;     // reads the bodies after the step
	for (float& S : Strength)
	{
		S = 1.0f;
	}
}

void UGladiatorPhysRig::Setup(int32 InSide, AColosseumArena::EKind InKind)
{
	Side = InSide;
	Kind = InKind;
	Delta.Init(FTransform::Identity, BNum);
	Target.Init(FTransform::Identity, BNum);
	if (FParse::Param(FCommandLine::Get(), TEXT("ColosseumPhysRecord")))
	{
		Mode = EMode::Record;
	}
	else if (AColosseumArena::IsFilm() && !FParse::Param(FCommandLine::Get(), TEXT("ColosseumPhysLive")) && LoadRecording())
	{
		Mode = EMode::Replay;
	}
	else
	{
		Mode = EMode::Live;
	}
	UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d: %s"), Side, Mode == EMode::Record ? TEXT("live, recording") : Mode == EMode::Replay ?
		*FString::Printf(TEXT("replaying %s (%d ticks)"), *RecordingPath(), Recorded.Num()) : TEXT("live"));
}

FString UGladiatorPhysRig::RecordingPath() const
{
#if PLATFORM_WASM
	// The browser version's copies at half the tick rate (tools/web_phys.py; Lookup interpolates between ticks)
	return FPaths::ProjectContentDir() / TEXT("WebData") / FString::Printf(TEXT("phys_fig%d.bin"), Side);
#else
	return FPaths::ProjectContentDir() / TEXT("Data") / FString::Printf(TEXT("phys_fig%d.bin"), Side);
#endif
}

bool UGladiatorPhysRig::LoadRecording()
{
	TArray<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *RecordingPath(), FILEREAD_Silent))
	{
		UE_LOG(LogTemp, Display, TEXT("Colosseum: no physics recording at %s: live physics"), *RecordingPath());
		return false;
	}
	FMemoryReader Ar(Bytes);
	uint32 Magic = 0;
	int32 Version = 0, InSide = -1, InKind = -1, NBodies = 0, NTicks = 0;
	float Dt = 0.0f;
	TArray<uint8> Tag;
	Tag.SetNumZeroed(32);
	Ar << Magic << Version << InSide << InKind << NBodies << NTicks << Dt;
	Ar.Serialize(Tag.GetData(), 32);
	const bool bQ16 = Magic == GladPhys::RecMagicQ16;
	if ((Magic != GladPhys::RecMagic && !bQ16) || Version != GladPhys::RigVersion || InSide != Side || InKind != int32(Kind) || NBodies != BNum || NTicks < 2)
	{
		UE_LOG(LogTemp, Warning, TEXT("Colosseum: physics recording %s is of another rig (version %d, figure %d, kind %d, %d bodies; this is version %d): live physics"),
			*RecordingPath(), Version, InSide, InKind, NBodies, GladPhys::RigVersion);
		return false;
	}
	Recorded.SetNum(NTicks);
	if (bQ16)
	{
		// per body the middle and step of its positions and relative positions, then per tick and body ten 16-bit
		// changes (position, rotation x 32767, relative position) summed in wrapping arithmetic
		float Range[BNum][12];
		uint16 Run[BNum][10] = {};
		for (int32 B = 0; B < BNum; ++B)
		{
			for (int32 J = 0; J < 12; ++J)
			{
				Ar << Range[B][J];
			}
		}
		for (FTick& K : Recorded)
		{
			Ar << K.Clock << K.Key;
			for (int32 B = 0; B < BNum; ++B)
			{
				float V[10];
				for (int32 J = 0; J < 10; ++J)
				{
					uint16 D = 0;
					Ar << D;
					Run[B][J] = uint16(Run[B][J] + D);
					V[J] = float(int16(Run[B][J]));
				}
				const float* R = Range[B];
				K.At[B] = FVector3f(R[0] + R[3] * V[0], R[1] + R[4] * V[1], R[2] + R[5] * V[2]);
				K.Rel[B] = FQuat4f(V[3], V[4], V[5], V[6]).GetNormalized();
				K.RelAt[B] = FVector3f(R[6] + R[9] * V[7], R[7] + R[10] * V[8], R[8] + R[11] * V[9]);
			}
		}
	}
	else
	{
		for (FTick& K : Recorded)
		{
			Ar << K.Clock << K.Key;
			for (int32 B = 0; B < BNum; ++B)
			{
				Ar << K.At[B] << K.Rel[B] << K.RelAt[B];
			}
		}
	}
	if (Ar.IsError())
	{
		Recorded.Reset();
		return false;
	}
	RecordedDt = Dt;
	FString TagS;
	for (uint8 C : Tag)
	{
		if (C)
		{
			TagS.AppendChar(TCHAR(C));
		}
	}
	UE_LOG(LogTemp, Display, TEXT("Colosseum: physics recording %s: %d ticks, %.3f-%.3f s, step %.4f s, made for the fight with BlowLog md5 %s"), *RecordingPath(), NTicks,
		Recorded[0].Clock, Recorded.Last().Clock, Dt, TagS.IsEmpty() ? TEXT("(not given)") : *TagS);
	return true;
}

void UGladiatorPhysRig::SaveRecording() const
{
	if (Recorded.Num() < 2)
	{
		return;
	}
	TArray<uint8> Bytes;
	FMemoryWriter Ar(Bytes);
	uint32 Magic = GladPhys::RecMagic;
	int32 Version = GladPhys::RigVersion, OutSide = Side, OutKind = int32(Kind), NBodies = BNum, NTicks = Recorded.Num();
	float Dt = (Recorded.Last().Clock - Recorded[0].Clock) / float(NTicks - 1);
	// (the fight it is of, for whoever reads it: the BlowLog's md5 as given, -ColosseumPhysRecordFight=)
	FString TagS;
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumPhysRecordFight="), TagS);
	TArray<uint8> Tag;
	Tag.SetNumZeroed(32);
	for (int32 i = 0; i < FMath::Min(TagS.Len(), 32); ++i)
	{
		Tag[i] = uint8(TagS[i]);
	}
	Ar << Magic << Version << OutSide << OutKind << NBodies << NTicks << Dt;
	Ar.Serialize(Tag.GetData(), 32);
	for (const FTick& K0 : Recorded)
	{
		FTick K = K0;
		Ar << K.Clock << K.Key;
		for (int32 B = 0; B < BNum; ++B)
		{
			Ar << K.At[B] << K.Rel[B] << K.RelAt[B];
		}
	}
	const bool bOk = FFileHelper::SaveArrayToFile(Bytes, *RecordingPath());
	UE_LOG(LogTemp, Display, TEXT("Colosseum: physics recording %s %s: %d ticks, %.3f-%.3f s (%d bytes)"), *RecordingPath(), bOk ? TEXT("written") : TEXT("NOT written"),
		NTicks, Recorded[0].Clock, Recorded.Last().Clock, Bytes.Num());
}

void UGladiatorPhysRig::EndPlay(const EEndPlayReason::Type Reason)
{
	if (Mode == EMode::Record)
	{
		SaveRecording();
	}
	if (Mode == EMode::Replay || bFellBack)
	{
		UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d: %d ticks replayed%s"), Side, Replayed, bFellBack ? TEXT(", then live physics") : TEXT(""));
	}
	Super::EndPlay(Reason);
}

void UGladiatorPhysRig::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	if (Mode != EMode::Replay && bBuilt)
	{
		Sample();
	}
	if (AGhostGladiator* G = Cast<AGhostGladiator>(GetOwner()))
	{
		G->PhysPost(DeltaTime);
	}
}

void UGladiatorPhysRig::Sample()
{
	FTick K;
	K.Clock = LastArenaClock;
	K.Key = LastKey;
	for (int32 B = 0; B < BNum; ++B)
	{
		if (!Bodies[B])
		{
			Delta[B] = FTransform::Identity;
			K.At[B] = FVector3f(Target[B].GetLocation());
			K.Rel[B] = FQuat4f::Identity;
			K.RelAt[B] = FVector3f::ZeroVector;
			continue;
		}
		const FTransform W = Bodies[B]->GetComponentTransform();
		Delta[B] = Target[B].Inverse() * W;
		// (the body's place in its target's frame: small, and smooth from tick to tick, so it interpolates well)
		const FTransform Rel = W * Target[B].Inverse();
		K.At[B] = FVector3f(Target[B].GetLocation());
		K.Rel[B] = FQuat4f(Rel.GetRotation());
		K.RelAt[B] = FVector3f(Rel.GetLocation());
	}
	if (Mode == EMode::Record)
	{
		Recorded.Add(K);
	}
}

bool UGladiatorPhysRig::Lookup(const TArray<FTransform>& T, float ArenaClock, uint32 FightKey, TArray<FTransform>& Out) const
{
	const int32 N = Recorded.Num();
	// (up to one recorded tick before the first or after the last: held at the end, for a tick rate that starts or
	// ends between the recorded ticks)
	const float Reach = FMath::Max(RecordedDt, 1e-4f);
	if (N < 2 || ArenaClock < Recorded[0].Clock - Reach || ArenaClock > Recorded.Last().Clock + Reach)
	{
		UE_LOG(LogTemp, Display, TEXT("Colosseum: physics recording for figure %d does not reach t=%.3f (%.3f-%.3f)"), Side, ArenaClock, N ? Recorded[0].Clock : 0.0f, N ? Recorded.Last().Clock : 0.0f);
		return false;
	}
	// the recorded ticks either side of the clock
	int32 Lo = 0, Hi = N - 1;
	while (Hi - Lo > 1)
	{
		const int32 Mid = (Lo + Hi) / 2;
		(Recorded[Mid].Clock <= ArenaClock ? Lo : Hi) = Mid;
	}
	const FTick& A = Recorded[Lo];
	const FTick& B = Recorded[Hi];
	const float Span = B.Clock - A.Clock;
	const float U = ArenaClock <= A.Clock ? 0.0f : ArenaClock >= B.Clock ? 1.0f : (Span > 1e-6f ? (ArenaClock - A.Clock) / Span : 0.0f);
	if (FightKey != A.Key && FightKey != B.Key)
	{
		UE_LOG(LogTemp, Display, TEXT("Colosseum: physics recording for figure %d is of another fight from t=%.3f (its decisions differ)"), Side, ArenaClock);
		return false;
	}
	Out.SetNum(BNum);
	float Worst = 0.0f;
	int32 WorstB = 0;
	for (int32 i = 0; i < BNum; ++i)
	{
		const FVector At = FVector(FMath::Lerp(A.At[i], B.At[i], U));
		const float Off = float(FVector::Dist(At, T[i].GetLocation()));
		if (Off > Worst)
		{
			Worst = Off;
			WorstB = i;
		}
		const FQuat Q = FQuat(FQuat4f::Slerp(A.Rel[i], B.Rel[i], U).GetNormalized());
		const FVector P = FVector(FMath::Lerp(A.RelAt[i], B.RelAt[i], U));
		Out[i] = FTransform(Q, P) * T[i];
	}
	if (Worst > GladPhys::ReplayTolerance)
	{
		UE_LOG(LogTemp, Display, TEXT("Colosseum: physics recording for figure %d is of another pose from t=%.3f (body %d's target %.1f cm off the recorded one)"), Side, ArenaClock, WorstB, Worst);
		return false;
	}
	return true;
}

UPhysicsConstraintComponent* UGladiatorPhysRig::Join(int32 A, int32 B, const FVector& At, int32 JMode)
{
	// JMode 0: a ball joint; 1: locked; 2: free (only to keep the two from colliding)
	if (!Bodies[A] || !Bodies[B])
	{
		return nullptr;
	}
	UPhysicsConstraintComponent* C = NewObject<UPhysicsConstraintComponent>(GetOwner());
	C->SetWorldLocation(At);
	C->RegisterComponent();
	const ELinearConstraintMotion Lin = JMode == 2 ? LCM_Free : LCM_Locked;
	const EAngularConstraintMotion Ang = JMode == 1 ? ACM_Locked : ACM_Free;
	C->SetLinearXLimit(Lin, 0.0f);
	C->SetLinearYLimit(Lin, 0.0f);
	C->SetLinearZLimit(Lin, 0.0f);
	C->SetAngularSwing1Limit(Ang, 0.0f);
	C->SetAngularSwing2Limit(Ang, 0.0f);
	C->SetAngularTwistLimit(Ang, 0.0f);
	C->ConstraintInstance.ProfileInstance.bDisableCollision = true;
	C->SetConstrainedComponents(Bodies[A], NAME_None, Bodies[B], NAME_None);
	Joints.Add(C);
	return C;
}

void UGladiatorPhysRig::Build(const AColosseumArena::FSkel& S)
{
	// the step: fixed (the film's 1/30 s) and in eight substeps of 1/240 s (a board swung 30 cm in a tick moves 4 cm a
	// substep); synchronous (this project does not tick physics asynchronously). Unless -ColosseumNoPhysBodies: nothing
	// else in the arena simulates.
	if (UPhysicsSettings* PS = GetMutableDefault<UPhysicsSettings>())
	{
		PS->bSubstepping = true;
		PS->bSubsteppingAsync = false;
		PS->MaxSubstepDeltaTime = 1.0f / 240.0f;
		PS->MaxSubsteps = 8;
	}
	// (the solver's deterministic mode, p.Chaos.Solver.Deterministic, is not used: it did not make two runs alike, and
	// with it and continuous collision Chaos stopped on an assertion in one run of five, in its CCD contact generation)
	AActor* Owner = GetOwner();
	// (nothing bounces: a board landing on the sand, or on his own arm, stays where it lands)
	UPhysicalMaterial* Dead = NewObject<UPhysicalMaterial>(this);
	Dead->Restitution = 0.0f;
	Dead->bOverrideRestitutionCombineMode = true;
	Dead->RestitutionCombineMode = EFrictionCombineMode::Min;
	Dead->Friction = 0.8f;
	// (the weapons slide off what they meet: a blade on a blade or a rim does not catch and hold there)
	UPhysicalMaterial* Slick = NewObject<UPhysicalMaterial>(this);
	Slick->Restitution = 0.0f;
	Slick->bOverrideRestitutionCombineMode = true;
	Slick->RestitutionCombineMode = EFrictionCombineMode::Min;
	Slick->Friction = 0.1f;
	Slick->bOverrideFrictionCombineMode = true;
	Slick->FrictionCombineMode = EFrictionCombineMode::Min;
	TArray<GladPhys::FPart> P;
	Bodies.SetNum(BNum);
	Names.SetNum(BNum);
	Target.SetNum(BNum);
	auto Prep = [&](UShapeComponent* C, int32 B)
	{
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::PhysicsOnly);
		C->SetCollisionObjectType(GladPhys::Channel(Slot(), GladPhys::GroupOf(B)));
		C->SetCollisionResponseToAllChannels(ECR_Ignore);
		const int32 G = GladPhys::GroupOf(B);
		for (int32 g = 0; g < 4; ++g)
		{
			C->SetCollisionResponseToChannel(GladPhys::Channel(1 - Slot(), g), ECR_Block);
			if (g != G || G == GladPhys::GKit)
			{
				C->SetCollisionResponseToChannel(GladPhys::Channel(Slot(), g), ECR_Block);
			}
		}
		C->SetCollisionResponseToChannel(GladPhys::SandChannel, ECR_Block);
		C->SetGenerateOverlapEvents(false);
		C->SetPhysMaterialOverride(B == BWeapon ? Slick : Dead);
		C->SetHiddenInGame(true);
		C->SetVisibility(false);
		C->SetEnableGravity(true);
		// (continuous collision for what is thin or fast: the boards, the blade, the fists)
		C->BodyInstance.bUseCCD = B == BShield || B == BWeapon || B == BFist0 || B == BFist1;
		// (more solver iterations than the project's: contacts against strong drives resolved fully)
		static FBoolProperty* OverrideIter = FindFProperty<FBoolProperty>(FBodyInstance::StaticStruct(), TEXT("bOverrideIterationCounts"));
		if (OverrideIter)
		{
			OverrideIter->SetPropertyValue_InContainer(&C->BodyInstance, true);
			C->BodyInstance.PositionSolverIterationCount = 16;
			C->BodyInstance.VelocitySolverIterationCount = 4;
			C->BodyInstance.ProjectionSolverIterationCount = 2;
		}
	};
	auto Make = [&](const GladPhys::FPart& Pt, int32 B) -> UShapeComponent*
	{
		UShapeComponent* C = nullptr;
		if (Pt.Shape == GladPhys::EShape::Capsule)
		{
			UCapsuleComponent* Cc = NewObject<UCapsuleComponent>(Owner);
			Cc->InitCapsuleSize(float(Pt.Ext.X), float(Pt.Ext.Z));
			C = Cc;
		}
		else if (Pt.Shape == GladPhys::EShape::Sphere)
		{
			USphereComponent* Cs = NewObject<USphereComponent>(Owner);
			Cs->InitSphereRadius(float(Pt.Ext.X));
			C = Cs;
		}
		else
		{
			UBoxComponent* Cb = NewObject<UBoxComponent>(Owner);
			Cb->InitBoxExtent(Pt.Ext);
			C = Cb;
		}
		Prep(C, B);
		C->SetWorldTransform(Pt.T);
		C->RegisterComponent();
		return C;
	};
	for (int32 B = 0; B < BNum; ++B)
	{
		GladPhys::Parts(Kind, S, Wrist, B, P);
		if (P.IsEmpty())
		{
			continue;
		}
		UShapeComponent* Main = Make(P[0], B);
		Main->SetSimulatePhysics(true);
		for (int32 i = 1; i < P.Num(); ++i)
		{
			UShapeComponent* W = Make(P[i], B);
			if (P[i].bOwnKitOnly)
			{
				W->SetCollisionResponseToAllChannels(ECR_Ignore);
				W->SetCollisionResponseToChannel(GladPhys::Channel(Slot(), GladPhys::GKit), ECR_Block);
			}
			W->AttachToComponent(Main, FAttachmentTransformRules(EAttachmentRule::KeepWorld, true));
			Welded.Add(W);
			if (B == BWeapon)
			{
				WeaponShapes.Add(W);
			}
			if (B == BShield)
			{
				ShieldShapes.Add(W);
			}
		}
		Bodies[B] = Main;
		Target[B] = P[0].T;
		if (B == BWeapon)
		{
			WeaponShapes.Add(Main);
		}
		if (B == BShield)
		{
			ShieldShapes.Add(Main);
		}
	}
	// the sand: its face the arena's ground (a planted foot's sole just on it)
	Ground = NewObject<UBoxComponent>(Owner);
	Ground->InitBoxExtent(FVector(4000.0, 4000.0, 50.0));
	Ground->SetMobility(EComponentMobility::Static);
	Ground->SetCollisionEnabled(ECollisionEnabled::PhysicsOnly);
	Ground->SetCollisionObjectType(GladPhys::SandChannel);
	Ground->SetCollisionResponseToAllChannels(ECR_Ignore);
	Ground->SetPhysMaterialOverride(Dead);
	for (int32 g = 0; g < 4; ++g)
	{
		Ground->SetCollisionResponseToChannel(GladPhys::Channel(Slot(), g), ECR_Block);
	}
	Ground->SetHiddenInGame(true);
	Ground->SetVisibility(false);
	Ground->SetWorldLocation(FVector(S.Pos.X, S.Pos.Y, -50.0));
	Ground->RegisterComponent();
	// the joints, at the pose's own (a ball joint each; the kit locked in its fist)
	// (each ball joint kept where this tick's target has it on both its bodies, Drive: the trunk is one body, but the
	// shoulders, the hips and the neck move about on it as the spine bends and the shoulders shrug)
	auto Ball = [&](int32 A, int32 B, int32 Point, int32 s)
	{
		const FVector At = Point == 0 ? S.Neck : Point == 1 ? S.Sh[s] : Point == 2 ? S.Elbow[s] : Point == 3 ? Wrist[s] : Point == 4 ? S.Hip[s] : Point == 5 ? S.Knee[s] : S.Ankle[s];
		if (UPhysicsConstraintComponent* C = Join(A, B, At, 0))
		{
			Balls.Add({C, A, B, Point, s});
		}
	};
	Ball(BTrunk, BHead, 0, 0);
	for (int32 s = 0; s < 2; ++s)
	{
		Ball(BTrunk, BUpper0 + s, 1, s);
		Ball(BUpper0 + s, BFore0 + s, 2, s);
		Ball(BFore0 + s, BFist0 + s, 3, s);
		Ball(BTrunk, BThigh0 + s, 4, s);
		Ball(BThigh0 + s, BShin0 + s, 5, s);
		Ball(BShin0 + s, BFoot0 + s, 6, s);
		// (the head and the upper arms overlap at the shoulders in the arena's shapes, as the helmet's flare does)
		Join(BHead, BUpper0 + s, S.Sh[s], 2);
	}
	// (the long shafts, the trident and the hoplomachus's spear, clear of his own body and arms: the arena's pose carries
	// them across his trunk and through his forearms, and met there they twisted him off his pose, 30 to 50 degrees for
	// seconds at a time (film 88-95 and 121-131 s); they still meet the other man and his kit)
	if (S.Kind == AColosseumArena::EKind::Retiarius || S.Kind == AColosseumArena::EKind::Hoplomachus)
	{
		for (UShapeComponent* C : WeaponShapes)
		{
			for (int32 g = GladPhys::GTrunk; g <= GladPhys::GLegs; ++g)
			{
				C->SetCollisionResponseToChannel(GladPhys::Channel(Slot(), g), ECR_Ignore);
			}
		}
	}
	Grip = Join(BFist0, BShield, S.Hand[0], 1);
	bGripHeld = Grip != nullptr;
	GripRel = Bodies[BShield] && Bodies[BFist0] ? Bodies[BShield]->GetComponentTransform().GetRelativeTransform(Bodies[BFist0]->GetComponentTransform()) : FTransform::Identity;
	WeaponFist = GladPhys::WeaponHandOf(S);
	WeaponGrip = Join(BFist0 + WeaponFist, BWeapon, S.Hand[WeaponFist], 1);
	// (the weapon's forearm lies along the grip and does not collide with it; the net fighter's trident goes from hand
	// to hand and lies along both arms. The shield arm does collide with its own board: that is what keeps a fallen
	// man's arm from coming through the front of his shield, as it did with a free joint here (up to 6.8 cm, film
	// 58.8-60.2))
	Join(BFore1, BWeapon, S.Hand[1], 2);
	if (Kind == AColosseumArena::EKind::Retiarius)
	{
		Join(BFore0, BWeapon, S.Hand[0], 2);
		Join(BFist0 + (1 - WeaponFist), BWeapon, S.Hand[1 - WeaponFist], 2);
	}
	// the drives: one world-space control a body, ticked here, after the targets are set
	Control = NewObject<UPhysicsControlComponent>(Owner);
	Control->RegisterComponent();
	Control->SetComponentTickEnabled(false);
	for (int32 B = 0; B < BNum; ++B)
	{
		if (!Bodies[B])
		{
			continue;
		}
		Names[B] = FName(*FString::Printf(TEXT("Glad%d_Body%d"), Side, B));
		FPhysicsControlTarget T;
		T.TargetPosition = Target[B].GetLocation();
		T.TargetOrientation = Target[B].Rotator();
		T.bApplyControlPointToTarget = true;
		Control->CreateNamedControl(Names[B], nullptr, NAME_None, Bodies[B], NAME_None, GladPhys::DataOf(B, 1.0f), T, NAME_None);
	}
	bBuilt = true;
	UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig built for figure %d (%d bodies, %d welded shapes, %d joints)"), Side, BNum, Welded.Num(), Joints.Num());
}

void UGladiatorPhysRig::Teleport(const TArray<FTransform>& To)
{
	for (int32 B = 0; B < BNum; ++B)
	{
		if (Bodies[B])
		{
			Bodies[B]->SetWorldTransform(To[B], false, nullptr, ETeleportType::TeleportPhysics);
			Bodies[B]->SetPhysicsLinearVelocity(FVector::ZeroVector);
			Bodies[B]->SetPhysicsAngularVelocityInRadians(FVector::ZeroVector);
		}
	}
}

void UGladiatorPhysRig::SetRunning(bool bOn)
{
	if (bOn == bRunning)
	{
		return;
	}
	bRunning = bOn;
	SetComponentTickEnabled(bOn);
	if (!bBuilt)
	{
		return;
	}
	Held.SetNum(BNum);
	for (int32 B = 0; B < BNum; ++B)
	{
		UShapeComponent* C = Bodies[B];
		if (!C)
		{
			continue;
		}
		FHeld& H = Held[B];
		if (!bOn)
		{
			H = {C->GetComponentTransform(), C->GetPhysicsLinearVelocity(), C->GetPhysicsAngularVelocityInRadians()};
			C->SetSimulatePhysics(false);     // (kinematic, at rest: it costs the solver nothing, and its joints stay)
		}
		else
		{
			C->SetSimulatePhysics(true);
			C->SetWorldTransform(H.At, false, nullptr, ETeleportType::TeleportPhysics);
			C->SetPhysicsLinearVelocity(H.Vel);
			C->SetPhysicsAngularVelocityInRadians(H.Spin);
		}
	}
}

void UGladiatorPhysRig::Drive(const AColosseumArena::FSkel& Pose, const AColosseumArena::FSkel& S, float Dt, float ArenaClock, uint32 FightKey, bool bLandingBlow)
{
	(void)Pose;
	Drawn = S;
	Clock += Dt;
	// the arena started afresh (the film warms up, then starts the fights again from the beginning): a recording kept
	// only from the last start, and a replay that had fallen back to live physics tried again from the start
	if (ArenaClock < LastArenaClock - 1e-3f)
	{
		if (Mode == EMode::Record && !Recorded.IsEmpty())
		{
			UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d: the arena started afresh at t=%.3f; recording from here (%d ticks before dropped)"), Side, ArenaClock, Recorded.Num());
			Recorded.Reset();
		}
		else if (Mode == EMode::Live && bFellBack)
		{
			UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d: the arena started afresh at t=%.3f; replaying again"), Side, ArenaClock);
			Mode = EMode::Replay;
			bFellBack = false;
		}
	}
	LastArenaClock = ArenaClock;
	LastKey = FightKey;
	TArray<FTransform> T;
	T.SetNum(BNum);
	TArray<GladPhys::FPart> P;
	for (int32 B = 0; B < BNum; ++B)
	{
		GladPhys::Parts(Kind, S, Wrist, B, P);
		T[B] = P.IsEmpty() ? FTransform::Identity : P[0].T;
	}
	if (Mode == EMode::Replay)
	{
		TArray<FTransform> W;
		if (Lookup(T, ArenaClock, FightKey, W))
		{
			for (int32 B = 0; B < BNum; ++B)
			{
				Delta[B] = T[B].Inverse() * W[B];
			}
			Target = T;
			++Replayed;
			return;
		}
		// the recording does not hold from here: live physics, from the pose replayed last
		Mode = EMode::Live;
		bFellBack = true;
		Build(S);
		TArray<FTransform> From;
		From.SetNum(BNum);
		for (int32 B = 0; B < BNum; ++B)
		{
			From[B] = T[B] * Delta[B];
		}
		Teleport(From);
		UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d: live physics from t=%.3f, after %d ticks replayed"), Side, ArenaClock, Replayed);
	}
	if (!bBuilt)
	{
		Build(S);
	}
	// the pose put elsewhere at once (the arena starting its fights afresh): every body put there. Only then: a body far
	// off its target because it has fallen there stays where it is (teleported, it came down inside whatever the
	// target had it in, a board through its own arm, and stayed so)
	float TargetJump = 0.0f, Far = 0.0f;
	for (int32 B = 0; B < BNum; ++B)
	{
		if (Bodies[B])
		{
			TargetJump = FMath::Max(TargetJump, float(FVector::Dist(Target[B].GetLocation(), T[B].GetLocation())));
			Far = FMath::Max(Far, float(FVector::Dist(Bodies[B]->GetComponentLocation(), T[B].GetLocation())));
		}
	}
	const bool bJump = TargetJump > 80.0f && Far > 80.0f;
	if (bJump)
	{
		Teleport(T);
		UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d put on its pose at t=%.3f (the pose moved %.0f cm at once)"), Side, ArenaClock, TargetJump);
	}
	// the trident taken from the left hand into both (the net cast): locked into the right fist, from where it now is
	if (Bodies[BWeapon] && GladPhys::WeaponHandOf(S) != WeaponFist)
	{
		WeaponFist = GladPhys::WeaponHandOf(S);
		const FTransform Fist = Bodies[BFist0 + WeaponFist]->GetComponentTransform();
		const FTransform WeaponAt = T[BWeapon].GetRelativeTransform(T[BFist0 + WeaponFist]) * Fist;
		Bodies[BWeapon]->SetWorldTransform(WeaponAt, false, nullptr, ETeleportType::TeleportPhysics);
		Bodies[BWeapon]->SetPhysicsLinearVelocity(Bodies[BFist0 + WeaponFist]->GetPhysicsLinearVelocity());
		if (WeaponGrip)
		{
			WeaponGrip->DestroyComponent();
			Joints.Remove(WeaponGrip);
		}
		WeaponGrip = Join(BFist0 + WeaponFist, BWeapon, Fist.GetLocation(), 1);
		Join(BFist0 + (1 - WeaponFist), BWeapon, Fist.GetLocation(), 2);
		UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d: the weapon now in fist %d (t=%.3f)"), Side, WeaponFist, ArenaClock);
	}
	// a blow that is to land passes the other man's board and weapon (as the arena's own contact solve lets it), so it
	// reaches its mark; every other blow is stopped where it meets them
	if (bLandingBlow != bWeaponPasses)
	{
		bWeaponPasses = bLandingBlow;
		for (UShapeComponent* C : WeaponShapes)
		{
			C->SetCollisionResponseToChannel(GladPhys::Channel(1 - Slot(), GladPhys::GKit), bWeaponPasses || bWeaponLoose ? ECR_Ignore : ECR_Block);
		}
	}
	// the board let go (laid down for an appeal) and taken up again
	if (Bodies[BShield] && Bodies[BFist0])
	{
		// (laid down, it lies clear of his own body, which kneels beside it, and is driven to where it lies; taken up,
		// it is carried up to the fist on the pose's own path, and gripped again once the pose has it at his guard and
		// it is within 3 cm and 10 degrees of the fist's grip, or after 0.8 s whatever is left)
		ShieldDrive = T[BShield];
		auto Loose = [&](bool bLoose)
		{
			if (bLoose == bBoardLoose)
			{
				return;
			}
			bBoardLoose = bLoose;
			// (all of him: solid to his trunk or head, it caught there on the way up and was gripped wedged, which
			// twisted him up to 68 degrees off his pose for the rest of the fight)
			for (UShapeComponent* C : ShieldShapes)
			{
				for (int32 g = GladPhys::GTrunk; g <= GladPhys::GLegs; ++g)
				{
					C->SetCollisionResponseToChannel(GladPhys::Channel(Slot(), g), bLoose ? ECR_Ignore : ECR_Block);
				}
			}
		};
		if (S.bShieldDropped && bGripHeld && Grip)
		{
			// (let go where the fist has brought it: the pose lays it down faster than the arm reaches, and the board
			// glides the rest of the way down to where it lies, below)
			LetGoAt = Bodies[BShield]->GetComponentTransform();
			Grip->BreakConstraint();
			bGripHeld = false;
			TakeUpTime = 0.0f;
			Loose(true);
		}
		if (S.bShieldDropped && !bGripHeld)
		{
			// (over a quarter second, eased, from where it was let go to where it lies: its target set there at once,
			// the drive's target speed would snap it down in a tick)
			const float A = FMath::SmoothStep(0.0f, 0.25f, TakeUpTime);
			TakeUpTime += Dt;
			if (A < 1.0f)
			{
				ShieldDrive.SetLocation(FMath::Lerp(LetGoAt.GetLocation(), T[BShield].GetLocation(), double(A)));
				ShieldDrive.SetRotation(FQuat::Slerp(LetGoAt.GetRotation(), T[BShield].GetRotation(), A));
			}
		}
		else if (!S.bShieldDropped && !bGripHeld)
		{
			// (gripped again as it was held, the pose's own board turned flat to lie being the take-up's, not the grip's)
			if (!bTakingUp)
			{
				bTakingUp = true;
				TakeUpTime = 0.0f;
			}
			// (on its way up it is put where the pose has it, tick by tick: driven there, it lagged the pose's quick lift by
			// some 20 cm and went through his face, 10 cm deep)
			if (Dt > 0.0f)
			{
				Bodies[BShield]->SetPhysicsLinearVelocity((T[BShield].GetLocation() - Bodies[BShield]->GetComponentLocation()) / Dt);
			}
			Bodies[BShield]->SetWorldTransform(T[BShield], false, nullptr, ETeleportType::TeleportPhysics);
			const FTransform Fist = Bodies[BFist0]->GetComponentTransform();
			const FTransform ShieldAt = GripRel * Fist;
			const FTransform Now = Bodies[BShield]->GetComponentTransform();
			TakeUpTime += Dt;
			// (not before the pose has brought it up to his guard, S.Appeal below 0.2: gripped on the way, it was carried
			// past his face as the fist rose, where the pose's own board, still turning up from flat, is clear of it)
			if ((S.Appeal < 0.2f && FVector::Dist(Now.GetLocation(), ShieldAt.GetLocation()) < 3.0 && Now.GetRotation().AngularDistance(ShieldAt.GetRotation()) < FMath::DegreesToRadians(10.0f))
				|| TakeUpTime > 0.8f || bJump)
			{
				UE_LOG(LogTemp, Display, TEXT("physics rig for figure %d: the board gripped again %.1f cm off the grip, after %.2f s (t=%.3f)"), Side,
					FVector::Dist(Now.GetLocation(), ShieldAt.GetLocation()), TakeUpTime, ArenaClock);
				Bodies[BShield]->SetWorldTransform(ShieldAt, false, nullptr, ETeleportType::TeleportPhysics);
				Bodies[BShield]->SetPhysicsLinearVelocity(Bodies[BFist0]->GetPhysicsLinearVelocity());
				if (Grip)
				{
					Grip->DestroyComponent();
					Joints.Remove(Grip);
				}
				Grip = Join(BFist0, BShield, Fist.GetLocation(), 1);
				bGripHeld = Grip != nullptr;
				TakeUpTime = 0.0f;
				bTakingUp = false;
				LooseHold = 0.5f;
			}
		}
		// (going over, lying and getting up, his legs pass his own board: held low on his falling side it caught a shin
		// stepping back under its rim and folded the knee, 100 degrees, as the pose had him go over on a straight leg.
		// Not in a stumble that does not bring him down: there the board, let through, went 9 cm into a thigh)
		{
			const bool bPass = S.Balance >= 2 || (S.Balance == 1 && S.Defeat >= 0) || bBoardLoose;
			if (bPass != bLegsPassBoard)
			{
				bLegsPassBoard = bPass;
				for (UShapeComponent* C : ShieldShapes)
				{
					C->SetCollisionResponseToChannel(GladPhys::Channel(Slot(), GladPhys::GLegs), bPass ? ECR_Ignore : ECR_Block);
				}
			}
		}
		// (gripped again, it stays clear of his body for half a second more, as the pose lifts it from beside his legs to
		// his guard: made solid where it is gripped, beside or in a thigh, it wedges there and twists him off his pose,
		// up to 65 degrees and 30 cm)
		if (bGripHeld && bBoardLoose)
		{
			LooseHold -= Dt;
			if (LooseHold <= 0.0f)
			{
				Loose(false);
			}
		}
	}
	// the weapon struck from his hand (the arena's disarm): let go, and carried on the arena's own flight to where it
	// lies (its bounce and slide are the arena's, FFigure::FlyAt), put where the pose has it each tick and solid to
	// nothing meanwhile (a sword spinning at 4 m/s through his own arm and the sand would be knocked about, or
	// knock him); taken up into the fist again as the target has it there, and solid again half a second later (as
	// the board: made solid where it is gripped, beside a thigh, it would wedge there). Its shapes' responses change,
	// not their collision (switching that rebuilds the body under its joints)
	if (Bodies[BWeapon] && Bodies[BFist1] && Kind != AColosseumArena::EKind::Retiarius)
	{
		auto Solid = [&](bool bSolid)
		{
			for (UShapeComponent* C : WeaponShapes)
			{
				for (int32 g = 0; g < 4; ++g)
				{
					C->SetCollisionResponseToChannel(GladPhys::Channel(1 - Slot(), g), bSolid && !(g == GladPhys::GKit && bWeaponPasses) ? ECR_Block : ECR_Ignore);
					C->SetCollisionResponseToChannel(GladPhys::Channel(Slot(), g), bSolid ? ECR_Block : ECR_Ignore);
				}
			}
		};
		if (S.bWeaponLoose && WeaponGrip)
		{
			WeaponGrip->BreakConstraint();
			WeaponGrip = nullptr;
			bWeaponLoose = true;
			Solid(false);
			UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d: the weapon let go (t=%.3f)"), Side, ArenaClock);
		}
		if (S.bWeaponLoose)
		{
			if (Dt > 0.0f)
			{
				Bodies[BWeapon]->SetPhysicsLinearVelocity((T[BWeapon].GetLocation() - Bodies[BWeapon]->GetComponentLocation()) / Dt);
			}
			Bodies[BWeapon]->SetWorldTransform(T[BWeapon], false, nullptr, ETeleportType::TeleportPhysics);
		}
		else if (bWeaponLoose && !WeaponGrip)
		{
			const FTransform Fist = Bodies[BFist1]->GetComponentTransform();
			const FTransform At = T[BWeapon].GetRelativeTransform(T[BFist1]) * Fist;
			Bodies[BWeapon]->SetWorldTransform(At, false, nullptr, ETeleportType::TeleportPhysics);
			Bodies[BWeapon]->SetPhysicsLinearVelocity(Bodies[BFist1]->GetPhysicsLinearVelocity());
			Bodies[BWeapon]->SetPhysicsAngularVelocityInRadians(Bodies[BFist1]->GetPhysicsAngularVelocityInRadians());
			WeaponGrip = Join(BFist1, BWeapon, Fist.GetLocation(), 1);
			WeaponHold = 0.5f;
			UE_LOG(LogTemp, Display, TEXT("Colosseum: physics rig for figure %d: the weapon gripped again (t=%.3f)"), Side, ArenaClock);
		}
		else if (bWeaponLoose && WeaponGrip)
		{
			WeaponHold -= Dt;
			if (WeaponHold <= 0.0f)
			{
				bWeaponLoose = false;
				Solid(true);
			}
		}
	}
	// the ball joints where this target has them, on each body; while he falls and lies they stay where they were on
	// the bodies, so the falling target's own shifts (its spine and shoulders re-bent tick by tick) are not fed into the
	// joints as knocks against his own board; as he rises they follow back, critically damped at 2 Hz (as the drawn
	// bones do, AGhostGladiator::PhysPost), and are live again once he stands
	const float AW = 2.0f * UE_PI * 2.0f, AEx = FMath::Exp(-AW * Dt);
	auto Follow = [&](FVector& X, FVector& V, const FVector& To)
	{
		const FVector E = X - To;
		const FVector C = V + E * AW;
		X = To + (E + C * Dt) * AEx;
		V = (V - C * (AW * Dt)) * AEx;
	};
	static const float WristTwistLimit = GladPhys::Param(TEXT("ColosseumPhysWristTwist="), 30.0f), WristSwingLimit = GladPhys::Param(TEXT("ColosseumPhysWristSwing="), 35.0f);
	for (FBall& J : Balls)
	{
		const int32 s = J.Side;
		const FVector At = J.Point == 0 ? S.Neck : J.Point == 1 ? S.Sh[s] : J.Point == 2 ? S.Elbow[s] : J.Point == 3 ? Wrist[s] : J.Point == 4 ? S.Hip[s] : J.Point == 5 ? S.Knee[s] : S.Ankle[s];
		const FVector W1 = T[J.A].InverseTransformPosition(At), W2 = T[J.B].InverseTransformPosition(At);
		if (!J.bHave || S.Balance < 2 || Dt <= 0.0f)
		{
			J.L1 = W1;
			J.L2 = W2;
			J.V1 = J.V2 = FVector::ZeroVector;
			J.bHave = true;
		}
		else if (S.Balance >= 4)
		{
			Follow(J.L1, J.V1, W1);
			Follow(J.L2, J.V2, W2);
		}
		if (J.C)
		{
			J.C->SetConstraintReferencePosition(EConstraintFrame::Frame1, J.L1);
			J.C->SetConstraintReferencePosition(EConstraintFrame::Frame2, J.L2);
		}
		// the wrist held within WristTwist degrees of the pose's turn about the forearm and WristSwing of its bend, while
		// he stands (free as he falls, lies and rises): left free, a fist locked to a weapon that met the other man went
		// with the weapon, bent up to 150 degrees at the wrist (the net fighter's right on his trident's butt, film 64-67)
		if (J.C && J.Point == 3)
		{
			const bool bWant = S.Balance < 2 && WristTwistLimit > 0.0f;
			if (bWant != J.bLimited)
			{
				J.bLimited = bWant;
				J.C->SetAngularTwistLimit(bWant ? ACM_Limited : ACM_Free, WristTwistLimit);
				J.C->SetAngularSwing1Limit(bWant ? ACM_Limited : ACM_Free, WristSwingLimit);
				J.C->SetAngularSwing2Limit(bWant ? ACM_Limited : ACM_Free, WristSwingLimit);
			}
			if (bWant)
			{
				// (the limits' frames: the target's forearm line and a line across it, on both bodies as the target has
				// them, so the target itself is the middle of the limits)
				const FVector Xw = (Wrist[s] - S.Elbow[s]).GetSafeNormal();
				FVector Yw = FVector::CrossProduct(Xw, T[J.B].GetUnitAxis(EAxis::Z)).GetSafeNormal();
				if (Yw.IsNearlyZero())
				{
					Yw = FVector::CrossProduct(Xw, T[J.B].GetUnitAxis(EAxis::Y)).GetSafeNormal();
				}
				if (!Xw.IsNearlyZero() && !Yw.IsNearlyZero())
				{
					J.C->SetConstraintReferenceOrientation(EConstraintFrame::Frame1, T[J.A].InverseTransformVectorNoScale(Xw), T[J.A].InverseTransformVectorNoScale(Yw));
					J.C->SetConstraintReferenceOrientation(EConstraintFrame::Frame2, T[J.B].InverseTransformVectorNoScale(Xw), T[J.B].InverseTransformVectorNoScale(Yw));
				}
			}
		}
	}
	// the drives let down as he falls (over some five ticks), held low while he lies, and raised as he gets up; the
	// trunk and head held more firmly than the limbs, so the limbs land where they fall and he does not roll off the
	// fall the arena has him make
	static const float FallTrunk = GladPhys::Param(TEXT("ColosseumPhysFallTrunk="), 0.6f), FallLimb = GladPhys::Param(TEXT("ColosseumPhysFallLimb="), 0.3f);
	static const float DownTrunk = GladPhys::Param(TEXT("ColosseumPhysDownTrunk="), 0.7f), DownLimb = GladPhys::Param(TEXT("ColosseumPhysDownLimb="), 0.5f);
	static const float RiseLimb = GladPhys::Param(TEXT("ColosseumPhysRiseLimb="), 0.5f), BlowArm = GladPhys::Param(TEXT("ColosseumPhysBlowArm="), 3.0f);
	Target = T;
	for (int32 B = 0; B < BNum; ++B)
	{
		if (!Bodies[B])
		{
			continue;
		}
		const bool bCore = B == BTrunk || B == BHead;
		// (rising, the limbs and the kit still held as low as lying: the getting-up choreography has the shield arm
		// through the board, and only soft drives let the board keep it out)
		const float Want = S.Balance == 2 ? (bCore ? FallTrunk : FallLimb) : S.Balance == 3 ? (bCore ? DownTrunk : DownLimb) : S.Balance >= 4 ? (bCore ? 1.0f : RiseLimb) : 1.0f;
		Strength[B] = FMath::FInterpConstantTo(Strength[B], Want, Dt, Want < Strength[B] ? 6.0f : 2.0f);
		// (the arm of a blow that is to land held harder, so the blade keeps up with its fast swing to the mark)
		const bool bBlowArm = bWeaponPasses && (B == BUpper1 || B == BFore1 || B == BFist1 || B == BWeapon || (Kind == AColosseumArena::EKind::Retiarius && (B == BUpper0 || B == BFore0 || B == BFist0)));
		Control->SetControlData(Names[B], GladPhys::DataOf(B, Strength[B] * (bBlowArm ? BlowArm : 1.0f)));
		const FTransform& To = B == BShield ? ShieldDrive : T[B];
		Control->SetControlTargetPositionAndOrientation(Names[B], To.GetLocation(), To.Rotator(), bJump ? 0.0f : Dt, true, true);
	}
	Control->UpdateTargetCaches(Dt);
	Control->UpdateControls(Dt);
}

void UGladiatorPhysRig::Read(AColosseumArena::FSkel& S) const
{
	if (!bBuilt && Mode != EMode::Replay)
	{
		return;
	}
	auto Of = [&](int32 B, const FVector& P) -> FVector
	{
		return Delta[B].TransformPosition(P);
	};
	auto Vec = [&](int32 B, const FVector& V) -> FVector
	{
		return Delta[B].TransformVectorNoScale(V);
	};
	auto Mid = [&](int32 A, int32 B, const FVector& P) { return (Of(A, P) + Of(B, P)) * 0.5; };
	const AColosseumArena::FSkel In = S;
	S.Pelvis = Of(BTrunk, In.Pelvis);
	S.Waist = Of(BTrunk, In.Waist);
	S.Chest = Of(BTrunk, In.Chest);
	S.Neck = Mid(BTrunk, BHead, In.Neck);
	S.Spine = Vec(BTrunk, In.Spine).GetSafeNormal();
	S.Rs = Vec(BTrunk, In.Rs).GetSafeNormal();
	S.Fs = Vec(BTrunk, In.Fs).GetSafeNormal();
	S.PelvisRt = Vec(BTrunk, In.PelvisRt).GetSafeNormal();
	S.Head = Of(BHead, In.Head);
	S.HeadUp = Vec(BHead, In.HeadUp).GetSafeNormal();
	for (int32 s = 0; s < 2; ++s)
	{
		S.Sh[s] = Mid(BTrunk, BUpper0 + s, In.Sh[s]);
		S.Elbow[s] = Mid(BUpper0 + s, BFore0 + s, In.Elbow[s]);
		S.Hand[s] = Of(BFist0 + s, In.Hand[s]);
		S.ArmSide[s] = Vec(BUpper0 + s, In.ArmSide[s]).GetSafeNormal();
		S.Hip[s] = Mid(BTrunk, BThigh0 + s, In.Hip[s]);
		S.Knee[s] = Mid(BThigh0 + s, BShin0 + s, In.Knee[s]);
		S.Ankle[s] = Mid(BShin0 + s, BFoot0 + s, In.Ankle[s]);
		S.Toe[s] = Of(BFoot0 + s, In.Toe[s]);
		S.Ball[s] = Of(BFoot0 + s, In.Ball[s]);
		// (the foot's body lies on the sand, but it may roll about its own length a little: its sole is not let below)
		S.Ball[s].Z = FMath::Max(S.Ball[s].Z, FMath::Min(In.Ball[s].Z, 1.045));
		S.Toe[s].Z = FMath::Max(S.Toe[s].Z, FMath::Min(In.Toe[s].Z, 0.0));
		S.LegSide[s] = Vec(BThigh0 + s, In.LegSide[s]).GetSafeNormal();
		// (the elbow's and the knee's side as the bodies bend them: the drawn limb is solved from its ends and that
		// side, so a knee pushed aside is drawn aside; nearly straight, the side turned with the upper body)
		auto SideOf = [](const FVector& A, const FVector& Mid, const FVector& B, const FVector& Kept)
		{
			const FVector Axis = (B - A).GetSafeNormal();
			const FVector Off = (Mid - A) - Axis * ((Mid - A) | Axis);
			const float W = FMath::SmoothStep(1.0f, 4.0f, float(Off.Size()));
			const FVector Out = (Off.GetSafeNormal() * W + Kept * (1.0f - W)).GetSafeNormal();
			return Out.IsNearlyZero() ? Kept : Out;
		};
		// (from the bodies, which lie on the drawn bones)
		const FVector DSh = Mid(BTrunk, BUpper0 + s, Drawn.Sh[s]), DEl = Mid(BUpper0 + s, BFore0 + s, Drawn.Elbow[s]), DHa = Mid(BFore0 + s, BFist0 + s, Wrist[s]);
		const FVector DHi = Mid(BTrunk, BThigh0 + s, Drawn.Hip[s]), DKn = Mid(BThigh0 + s, BShin0 + s, Drawn.Knee[s]), DAn = Mid(BShin0 + s, BFoot0 + s, Drawn.Ankle[s]);
		S.ArmSide[s] = SideOf(DSh, DEl, DHa, S.ArmSide[s]);
		S.LegSide[s] = SideOf(DHi, DKn, DAn, S.LegSide[s]);
		const FVector Fd = Vec(BFoot0 + s, In.FootDir[s]);
		const FVector Flat(Fd.X, Fd.Y, 0.0);
		S.FootDir[s] = Flat.IsNearlyZero() ? In.FootDir[s] : Flat.GetSafeNormal();
	}
	{
		S.ShieldC = Of(BShield, In.ShieldC);
		S.ShieldF = Vec(BShield, In.ShieldF).GetSafeNormal();
		S.ShieldU = Vec(BShield, In.ShieldU).GetSafeNormal();
		S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
	}
	{
		S.Blade = Vec(BWeapon, In.Blade).GetSafeNormal();
		S.BladeEdge = Vec(BWeapon, In.BladeEdge).GetSafeNormal();
		S.WeaponAt = In.bWeaponLoose ? Of(BWeapon, In.WeaponAt) : In.WeaponAt;
	}
}
