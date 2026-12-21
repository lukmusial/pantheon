#include "GhostGladiator.h"
#include "GladiatorPhys.h"

#include "Components/PoseableMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/Texture.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "Camera/PlayerCameraManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "UObject/UnrealType.h"

namespace
{
	enum ERole : uint8 { RNone, RPelvis, RSpine, RNeck, RHead, RClav, RUpper, RLower, RHand, RThigh, RCalf, RFoot, RBall };
	const FVector Up(0.0, 0.0, 1.0);
	constexpr float FigureLeg = 87.0f;      // the arena's thigh + shin (AColosseumArena::Joints)

	FQuat FrameXY(const FVector& X, const FVector& Y) { return FRotationMatrix::MakeFromXY(X, Y).ToQuat(); }
	FQuat FrameZY(const FVector& Z, const FVector& Y) { return FRotationMatrix::MakeFromZY(Z, Y).ToQuat(); }
	FVector Perp(const FVector& V, const FVector& Axis) { return (V - Axis * FVector::DotProduct(V, Axis)).GetSafeNormal(); }

	/** Two-bone IK as the arena's: the middle joint, and the side the bend goes to. Where the pole lies along the
	 * limb its side is undefined: it is blended there towards the side of the tick before (Prev, if known). */
	FVector Limb(const FVector& Root, FVector& Target, float L1, float L2, const FVector& Pole, FVector& OutSide, const FVector* Prev)
	{
		const FVector D = Target - Root;
		const float Dist = FMath::Clamp(float(D.Size()), 1.0f, L1 + L2 - 0.5f);
		const FVector Axis = D.GetSafeNormal();
		Target = Root + Axis * Dist;
		const float Along = (L1 * L1 - L2 * L2 + Dist * Dist) / (2.0f * Dist);
		const float Out = FMath::Sqrt(FMath::Max(L1 * L1 - Along * Along, 0.0f));
		const FVector PoleN = Pole.GetSafeNormal();
		const float W = FMath::SmoothStep(0.2f, 0.6f, float(FVector::CrossProduct(PoleN, Axis).Size()));
		OutSide = Prev ? Perp(PoleN * W + Perp(*Prev, Axis) * (1.0f - W), Axis) : Perp(PoleN, Axis);
		if (OutSide.IsNearlyZero())
		{
			OutSide = Perp(PoleN, Axis);
		}
		return Root + Axis * Along + OutSide * Out;
	}
}

AGhostGladiator::AGhostGladiator()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Body = CreateDefaultSubobject<UPoseableMeshComponent>(TEXT("Body"));
	Body->SetupAttachment(RootComponent);
	Body->SetCastShadow(false);
	Body->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Body->bAffectDistanceFieldLighting = false;
	Body->SetVisibleInRayTracing(false);
	for (int32 i = 0; i < 5; ++i) Spine[i] = INDEX_NONE;
	Neck[0] = Neck[1] = Clav[0] = Clav[1] = Ball[0] = Ball[1] = INDEX_NONE;
}

int32 AGhostGladiator::Bone(const TCHAR* Name) const
{
	const int32 I = Body->GetSkinnedAsset() ? Body->GetSkinnedAsset()->GetRefSkeleton().FindBoneIndex(FName(Name)) : INDEX_NONE;
	if (I == INDEX_NONE)
	{
		UE_LOG(LogTemp, Warning, TEXT("Colosseum: bone %s missing"), Name);
	}
	return I;
}

bool AGhostGladiator::Init(AColosseumArena* InArena, int32 InIndex, USkeletalMesh* Mesh)
{
	Arena = InArena;
	Index = InIndex;
	if (!Mesh || !InArena)
	{
		return false;
	}
	AddTickPrerequisiteActor(InArena);     // read the joints after the arena has posed its figures
	// every man drawn through Chaos (UGladiatorPhysRig), unless -ColosseumNoPhysBodies
	static const bool bPhysBodies = !FParse::Param(FCommandLine::Get(), TEXT("ColosseumNoPhysBodies"));
	if (bPhysBodies)
	{
		PhysRig = NewObject<UGladiatorPhysRig>(this, TEXT("PhysRig"));
		PhysRig->Setup(InIndex, InArena->GetKind(InIndex));
		PhysRig->RegisterComponent();
		bPhys = true;
		TurnLimit = 0.0f;     // (the bodies' motion is smooth already: drawn as the rig has it, with no lag)
	}
	Body->SetSkinnedAssetAndUpdate(Mesh);
	Body->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	Body->bEnableUpdateRateOptimizations = false;
	Body->SetBoundsScale(1.5f);

	const FReferenceSkeleton& Ref = Mesh->GetRefSkeleton();
	const int32 N = Ref.GetNum();
	RefLocal = Ref.GetRefBonePose();
	RefCS.SetNum(N);
	Parent.SetNum(N);
	Role.Init(RNone, N);
	for (int32 i = 0; i < N; ++i)
	{
		Parent[i] = Ref.GetParentIndex(i);
		RefCS[i] = Parent[i] == INDEX_NONE ? RefLocal[i] : RefLocal[i] * RefCS[Parent[i]];
	}

	Pelvis = Bone(TEXT("pelvis"));
	const TCHAR* SpineNames[5] = {TEXT("spine_01"), TEXT("spine_02"), TEXT("spine_03"), TEXT("spine_04"), TEXT("spine_05")};
	for (int32 i = 0; i < 5; ++i) Spine[i] = Bone(SpineNames[i]);
	Neck[0] = Bone(TEXT("neck_01"));
	Neck[1] = Bone(TEXT("neck_02"));
	Head = Bone(TEXT("head"));
	const TCHAR* Sfx[2] = {TEXT("l"), TEXT("r")};
	for (int32 s = 0; s < 2; ++s)
	{
		auto B = [&](const TCHAR* Stem) { return Bone(*FString::Printf(TEXT("%s_%s"), Stem, Sfx[s])); };
		Clav[s] = B(TEXT("clavicle"));
		Arm[s].A = B(TEXT("upperarm")); Arm[s].B = B(TEXT("lowerarm")); Arm[s].C = B(TEXT("hand"));
		Leg[s].A = B(TEXT("thigh")); Leg[s].B = B(TEXT("calf")); Leg[s].C = B(TEXT("foot"));
		Ball[s] = B(TEXT("ball"));
	}
	TArray<int32> Needed = {Pelvis, Neck[0], Neck[1], Head};
	for (int32 s = 0; s < 2; ++s)
	{
		Needed.Append({Clav[s], Arm[s].A, Arm[s].B, Arm[s].C, Leg[s].A, Leg[s].B, Leg[s].C});
	}
	for (int32 i = 0; i < 5; ++i) Needed.Add(Spine[i]);
	if (Needed.Contains(INDEX_NONE))
	{
		return false;
	}
	// the forearms' twist bones, each with how far along the forearm it lies (elbow 0, wrist 1)
	for (int32 s = 0; s < 2; ++s)
	{
		ForeTwist[s].Reset();
		const FVector E = RefCS[Arm[s].B].GetLocation(), W = RefCS[Arm[s].C].GetLocation();
		const double Len2 = FVector::DistSquared(E, W);
		for (int32 i = 0; i < N; ++i)
		{
			const FString Name = Ref.GetBoneName(i).ToString();
			if (Name.StartsWith(TEXT("lowerarm_twist")) && Name.EndsWith(FString::Printf(TEXT("_%s"), Sfx[s])) && Parent[i] == Arm[s].B && Len2 > 1.0)
			{
				const float F = FMath::Clamp(float(FVector::DotProduct(RefCS[i].GetLocation() - E, W - E) / Len2), 0.0f, 1.0f);
				ForeTwist[s].Add(TPair<int32, float>(i, F));
			}
		}
	}
	Role[Pelvis] = RPelvis;
	for (int32 i = 0; i < 5; ++i) Role[Spine[i]] = RSpine;
	Role[Neck[0]] = Role[Neck[1]] = RNeck;
	Role[Head] = RHead;
	for (int32 s = 0; s < 2; ++s)
	{
		Role[Clav[s]] = RClav;
		Role[Arm[s].A] = RUpper; Role[Arm[s].B] = RLower; Role[Arm[s].C] = RHand;
		Role[Leg[s].A] = RThigh; Role[Leg[s].B] = RCalf; Role[Leg[s].C] = RFoot;
		if (Ball[s] != INDEX_NONE) Role[Ball[s]] = RBall;
		for (FChain* C : {&Arm[s], &Leg[s]})
		{
			C->L1 = RefLocal[C->B].GetLocation().Size();
			C->L2 = RefLocal[C->C].GetLocation().Size();
		}
	}

	// the mesh's own frame: right from the left hip to the right, forward across it
	MeshRight = (RefCS[Leg[1].A].GetLocation() - RefCS[Leg[0].A].GetLocation()).GetSafeNormal2D();
	MeshFwd = FVector::CrossProduct(MeshRight, Up).GetSafeNormal();
	RefTorso = FrameZY(Up, MeshRight);
	HipMidOffset = 0.5 * (RefCS[Leg[0].A].GetLocation() + RefCS[Leg[1].A].GetLocation()) - RefCS[Pelvis].GetLocation();
	K = 0.5f * (Leg[0].L1 + Leg[0].L2 + Leg[1].L1 + Leg[1].L2) / FigureLeg;
	for (int32 s = 0; s < 2; ++s)
	{
		// the foot's contacts in the reference pose: the ball (its bone, on the ground) and the heel (under the ankle,
		// a little behind it), each from the foot bone
		const FVector FootP = RefCS[Leg[s].C].GetLocation();
		const FVector BallP = Ball[s] != INDEX_NONE ? RefCS[Ball[s]].GetLocation() : FootP + MeshFwd * 14.0f;
		RefToe[s] = (BallP - FootP).GetSafeNormal2D();
		RefBallRel[s] = BallP - FootP;
		RefHeelRel[s] = FVector(FootP.X, FootP.Y, 0.0) - RefToe[s] * 4.0f - FootP;
		BallHeight[s] = BallP.Z;
	}

	// the fists: each finger joint curled towards the palm about the line of the knuckles
	FistLocal = RefLocal;
	TArray<FTransform> FistCS = RefCS;
	for (int32 s = 0; s < 2; ++s)
	{
		auto B = [&](const TCHAR* Stem) { return Ref.FindBoneIndex(FName(*FString::Printf(TEXT("%s_%s"), Stem, Sfx[s]))); };
		const int32 Hand = Arm[s].C;
		const int32 Index01 = B(TEXT("index_01")), Pinky01 = B(TEXT("pinky_01")), Mid01 = B(TEXT("middle_01")), Mid02 = B(TEXT("middle_02"));
		const int32 Mid03 = B(TEXT("middle_03")), Ring01 = B(TEXT("ring_01"));
		if (Index01 == INDEX_NONE || Pinky01 == INDEX_NONE || Mid01 == INDEX_NONE)
		{
			FistLocalPos[s] = FVector::ZeroVector;
			RefFinger[s] = (RefCS[Hand].GetLocation() - RefCS[Arm[s].B].GetLocation()).GetSafeNormal();
			RefThumb[s] = MeshFwd;
			continue;
		}
		const FVector HandP = RefCS[Hand].GetLocation();
		const FVector Knuckles = (RefCS[Index01].GetLocation() - RefCS[Pinky01].GetLocation()).GetSafeNormal();   // towards the thumb
		const FVector Finger = (RefCS[Mid01].GetLocation() - HandP).GetSafeNormal();
		RefFinger[s] = Finger;
		// the fist's hole runs along the line of the knuckles (the fingers are curled about it, below), 75 degrees from
		// the hand's length in this body, not square across it: with the wrist straight a grip leaves the fist 75
		// degrees from the forearm, and the arena keeps a blade within 35 to 100 degrees of it (the wrist bent to the
		// little finger's side 40 degrees at most, to the thumb's 25), so the hand is closed round the hilt in line
		RefThumb[s] = Knuckles;
		// the palm faces the thigh in the A pose: towards the body's middle
		FVector Palm = FVector::CrossProduct(Knuckles, Finger).GetSafeNormal();
		const FVector Medial = -FVector(HandP.X, HandP.Y, 0.0).ProjectOnTo(MeshRight).GetSafeNormal();
		if (FVector::DotProduct(Palm, Medial) < 0.0)
		{
			Palm = -Palm;
		}
		const float Sign = FVector::DotProduct(FVector::CrossProduct(Knuckles, Finger), Palm) > 0.0 ? 1.0f : -1.0f;
		const FString Side = Sfx[s];
		for (int32 i = Hand + 1; i < RefCS.Num(); ++i)
		{
			// the hand's descendants (bone order puts children after parents)
			int32 p = Parent[i];
			bool bUnder = false;
			while (p != INDEX_NONE) { if (p == Hand) { bUnder = true; break; } p = Parent[p]; }
			if (!bUnder)
			{
				continue;
			}
			const FString Name = Ref.GetBoneName(i).ToString();
			float Deg = 0.0f;
			if (Name.StartsWith(TEXT("thumb")))
			{
				Deg = Name.Contains(TEXT("_01_")) ? 10.0f : Name.Contains(TEXT("_02_")) ? 25.0f : Name.Contains(TEXT("_03_")) ? 30.0f : 0.0f;
			}
			else if (!Name.Contains(TEXT("metacarpal")))
			{
				Deg = Name.Contains(TEXT("_01_")) ? 75.0f : Name.Contains(TEXT("_02_")) ? 95.0f : Name.Contains(TEXT("_03_")) ? 55.0f : 0.0f;
			}
			FistCS[i] = RefLocal[i] * FistCS[Parent[i]];
			if (Deg != 0.0f && !Name.Contains(TEXT("twist")))
			{
				const FQuat Carried = FistCS[Parent[i]].GetRotation() * RefCS[Parent[i]].GetRotation().Inverse();
				const FVector Axis = Carried.RotateVector(Name.StartsWith(TEXT("thumb")) ? Finger : Knuckles);
				FistCS[i].SetRotation(FQuat(Axis, Sign * FMath::DegreesToRadians(Deg)) * FistCS[i].GetRotation());
			}
			FistLocal[i] = FistCS[i].GetRelativeTransform(FistCS[Parent[i]]);
		}
		// the fist's middle: among the first and second joints of the four fingers, in the hand bone's frame
		FVector C = FVector::ZeroVector;
		int32 Num = 0;
		for (int32 b : {Index01, Mid01, Ring01, Pinky01, Mid02, Mid03})
		{
			if (b != INDEX_NONE) { C += FistCS[b].GetLocation(); ++Num; }
		}
		C /= FMath::Max(Num, 1);
		FistLocalPos[s] = RefCS[Hand].InverseTransformPosition(C);
	}
	CS = RefCS;
	Body->SetCustomPrimitiveDataFloat(0, float(Index));
	UE_LOG(LogTemp, Display, TEXT("Colosseum: figure %d on %s: %d bones, scale %.3f (arm %.1f+%.1f, leg %.1f+%.1f), forward %s"), Index, *Mesh->GetName(), N, K,
		Arm[0].L1, Arm[0].L2, Leg[0].L1, Leg[0].L2, *MeshFwd.ToString());
	return true;
}

UStaticMeshComponent* AGhostGladiator::AddKit(UStaticMesh* Mesh, FName BoneName, const FTransform& Placement)
{
	const int32 B = Body->GetSkinnedAsset() ? Body->GetSkinnedAsset()->GetRefSkeleton().FindBoneIndex(BoneName) : INDEX_NONE;
	if (!Mesh || B == INDEX_NONE)
	{
		UE_LOG(LogTemp, Warning, TEXT("Colosseum: kit %s on %s not added"), Mesh ? *Mesh->GetName() : TEXT("none"), *BoneName.ToString());
		return nullptr;
	}
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
	C->SetStaticMesh(Mesh);
	C->SetupAttachment(RootComponent);
	C->SetUsingAbsoluteLocation(true);
	C->SetUsingAbsoluteRotation(true);
	C->SetUsingAbsoluteScale(true);
	C->SetCastShadow(false);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->bAffectDistanceFieldLighting = false;
	C->SetVisibleInRayTracing(false);
	C->RegisterComponent();
	KitParts.Add(C);
	KitBones.Add(B);
	KitOffsets.Add(Placement * RefCS[B].Inverse());       // modelled in mesh space round the reference pose (or placed there)
	return C;
}

UStaticMeshComponent* AGhostGladiator::MakePart(UStaticMesh* Mesh)
{
	UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this);
	C->SetStaticMesh(Mesh);
	C->SetupAttachment(RootComponent);
	C->SetUsingAbsoluteLocation(true);
	C->SetUsingAbsoluteRotation(true);
	C->SetUsingAbsoluteScale(true);
	C->SetCastShadow(false);
	C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	C->SetVisibleInRayTracing(false);
	C->RegisterComponent();
	return C;
}

bool AGhostGladiator::Dress(AColosseumArena::EKind Kind, const FString& Folder)
{
	using EK = AColosseumArena::EKind;
	KitKind = Kind;
	auto Kit = [&Folder](const TCHAR* Name, const TCHAR* Smooth = nullptr) -> UStaticMesh*
	{
		// the smooth remake first ("...2", or a name of its own), then the piece as first made
		for (const FString& N : {FString(Smooth ? Smooth : TEXT("")), FString(Name) + TEXT("2"), FString(Name)})
		{
			if (!N.IsEmpty())
			{
				if (UStaticMesh* M = LoadObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s/%s.%s"), *Folder, *N, *N), nullptr, LOAD_NoWarn | LOAD_Quiet))
				{
					return M;
				}
			}
		}
		UE_LOG(LogTemp, Warning, TEXT("Colosseum: kit %s not found in %s"), Name, *Folder);
		return nullptr;
	};
	auto Wear = [&](const TCHAR* Name, const TCHAR* BoneName) { AddKit(Kit(Name), BoneName); };
	auto RightManica = [&]() { Wear(TEXT("SM_ManicaUpper"), TEXT("upperarm_r")); Wear(TEXT("SM_ManicaLower"), TEXT("lowerarm_r")); };
	// padded linen wraps on both lower legs, under a greave or alone (every type but the net fighter)
	if (Kind != EK::Retiarius)
	{
		Wear(TEXT("SM_FasciaL"), TEXT("calf_l")); Wear(TEXT("SM_FasciaR"), TEXT("calf_r"));
	}
	switch (Kind)
	{
	case EK::Murmillo:
		Wear(TEXT("SM_MurmilloHelmet"), TEXT("head")); RightManica(); Wear(TEXT("SM_GreaveLowL"), TEXT("calf_l")); Wear(TEXT("SM_Belt"), TEXT("pelvis"));
		SetWeapon(Kit(TEXT("SM_Gladius")), false); SetShield(Kit(TEXT("SM_Scutum")));
		break;
	case EK::Thraex:
		Wear(TEXT("SM_ThraexHelmet"), TEXT("head")); RightManica();
		Wear(TEXT("SM_GreaveHighL"), TEXT("calf_l")); Wear(TEXT("SM_GreaveHighR"), TEXT("calf_r"));
		Wear(TEXT("SM_LeggingL"), TEXT("thigh_l")); Wear(TEXT("SM_LeggingR"), TEXT("thigh_r")); Wear(TEXT("SM_Belt"), TEXT("pelvis"));
		SetWeapon(Kit(TEXT("SM_Sica"), TEXT("SM_SicaThraex2")), true); SetShield(Kit(TEXT("SM_Parmula")));
		break;
	case EK::Secutor:
		Wear(TEXT("SM_SecutorHelmet"), TEXT("head")); RightManica(); Wear(TEXT("SM_GreaveLowL"), TEXT("calf_l")); Wear(TEXT("SM_BeltWide"), TEXT("pelvis"));
		SetWeapon(Kit(TEXT("SM_Gladius")), false); SetShield(Kit(TEXT("SM_Scutum")));
		break;
	case EK::Provocator:
		Wear(TEXT("SM_ProvocatorHelmet"), TEXT("head")); Wear(TEXT("SM_Cardiophylax"), TEXT("spine_05")); RightManica();
		Wear(TEXT("SM_GreaveHighL"), TEXT("calf_l")); Wear(TEXT("SM_BeltWide"), TEXT("pelvis"));
		SetWeapon(Kit(TEXT("SM_Gladius")), false); SetShield(Kit(TEXT("SM_ProvocatorScutum")));
		break;
	case EK::Hoplomachus:
		Wear(TEXT("SM_HoplomachusHelmet"), TEXT("head")); RightManica();
		// greaves to mid-thigh: the shin piece and its thigh piece, over the quilted leggings
		Wear(TEXT("SM_HoplGreaveL"), TEXT("calf_l")); Wear(TEXT("SM_HoplGreaveR"), TEXT("calf_r"));
		Wear(TEXT("SM_HoplGreaveThighL"), TEXT("thigh_l")); Wear(TEXT("SM_HoplGreaveThighR"), TEXT("thigh_r"));
		Wear(TEXT("SM_LeggingL"), TEXT("thigh_l")); Wear(TEXT("SM_LeggingR"), TEXT("thigh_r")); Wear(TEXT("SM_Belt"), TEXT("pelvis"));
		SetWeapon(Kit(TEXT("SM_Hasta")), false); SetShield(Kit(TEXT("SM_Parma")));
		// the dagger in its sheath across the back of the belt, point to his right and a little down (mesh space: his
		// left +X, his back +Y), the flat against him. (It was drawn in the shield hand, its blade through the parma.)
		AddKit(Kit(TEXT("SM_PugioSheathed"), TEXT("SM_PugioSheathed")), TEXT("pelvis"),
			FTransform(FRotationMatrix::MakeFromXZ(FVector(-1.0, 0.0, -0.36).GetSafeNormal(), FVector(0, 1, 0)).ToQuat(), FVector(7.0, 13.5, 97.0)));
		break;
	case EK::Retiarius:
	{
		Wear(TEXT("SM_Galerus"), TEXT("upperarm_l")); Wear(TEXT("SM_ManicaUpperL"), TEXT("upperarm_l")); Wear(TEXT("SM_ManicaLowerL"), TEXT("lowerarm_l"));
		Wear(TEXT("SM_BeltWide"), TEXT("pelvis"));
		// the pugio in its sheath in the belt at the right hip, point down and a little back (mesh space: his right -X,
		// his back +Y), clear of the thigh as it swings forward
		const FVector X = FVector(0.0, 0.25, -1.0).GetSafeNormal();
		AddKit(Kit(TEXT("SM_PugioSheathed"), TEXT("SM_PugioSheathed")), TEXT("pelvis"), FTransform(FRotationMatrix::MakeFromXZ(X, FVector(-1, 0, 0)).ToQuat(), FVector(-18.5, 6.0, 94.0)));
		SetWeapon(Kit(TEXT("SM_Trident")), false);
		NetHeld = MakePart(Kit(TEXT("SM_NetFolded")));
		NetThrown = MakePart(Kit(TEXT("SM_NetSpread")));
		NetThrown->SetVisibility(false);
		break;
	}
	}
	return true;
}

UStaticMeshComponent* AGhostGladiator::SetWeapon(UStaticMesh* Mesh, bool bCurved)
{
	bCurvedWeapon = bCurved;
	Weapon = NewObject<UStaticMeshComponent>(this);
	Weapon->SetStaticMesh(Mesh);
	Weapon->SetupAttachment(RootComponent);
	Weapon->SetUsingAbsoluteLocation(true);
	Weapon->SetUsingAbsoluteRotation(true);
	Weapon->SetUsingAbsoluteScale(true);
	Weapon->SetCastShadow(false);
	Weapon->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Weapon->SetVisibleInRayTracing(false);
	Weapon->RegisterComponent();
	return Weapon;
}

UStaticMeshComponent* AGhostGladiator::SetShield(UStaticMesh* Mesh)
{
	Shield = NewObject<UStaticMeshComponent>(this);
	Shield->SetStaticMesh(Mesh);
	Shield->SetupAttachment(RootComponent);
	Shield->SetUsingAbsoluteLocation(true);
	Shield->SetUsingAbsoluteRotation(true);
	Shield->SetUsingAbsoluteScale(true);
	Shield->SetCastShadow(false);
	Shield->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Shield->SetVisibleInRayTracing(false);
	Shield->RegisterComponent();
	return Shield;
}

TArray<UPrimitiveComponent*> AGhostGladiator::GetPrimitives() const
{
	TArray<UPrimitiveComponent*> Out = {Body};
	for (UStaticMeshComponent* C : KitParts) Out.Add(C);
	for (UStaticMeshComponent* C : {Weapon.Get(), Shield.Get(), Dagger.Get(), NetHeld.Get(), NetThrown.Get()})
	{
		if (C) Out.Add(C);
	}
	return Out;
}

void AGhostGladiator::SetMaterials(UMaterialInterface* BodyMaterial, UMaterialInterface* KitMaterial)
{
	for (UPrimitiveComponent* P : GetPrimitives())
	{
		UMaterialInterface* M = P == Body ? BodyMaterial : KitMaterial;
		for (int32 i = 0; i < P->GetNumMaterials(); ++i)
		{
			P->SetMaterial(i, M);
		}
		P->SetCustomPrimitiveDataFloat(0, float(Index));
	}
}

FTransform AGhostGladiator::BoneWorld(FName BoneName) const
{
	const int32 B = Body->GetSkinnedAsset() ? Body->GetSkinnedAsset()->GetRefSkeleton().FindBoneIndex(BoneName) : INDEX_NONE;
	return CS.IsValidIndex(B) ? CS[B] * ComponentToWorld : FTransform::Identity;
}

void AGhostGladiator::SetShown(bool bShown)
{
	SetActorHiddenInGame(!bShown);
}

void AGhostGladiator::SetCustomDepth(bool bOn, int32 Stencil)
{
	for (UPrimitiveComponent* P : GetPrimitives())
	{
		P->SetRenderCustomDepth(bOn);
		P->SetCustomDepthStencilValue(Stencil);
	}
}

void AGhostGladiator::AddHeadHair(const TCHAR* GroomPath, float StrandWidth)
{
	// the groom component by name, so this module needs nothing of the hair plugin's at build time
	UClass* GroomClass = LoadClass<USceneComponent>(nullptr, TEXT("/Script/HairStrandsCore.GroomComponent"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	UObject* Groom = LoadObject<UObject>(nullptr, GroomPath, nullptr, LOAD_NoWarn | LOAD_Quiet);
	UFunction* SetGroom = GroomClass ? GroomClass->FindFunctionByName(TEXT("SetGroomAsset")) : nullptr;
	if (!Groom || !SetGroom)
	{
		UE_LOG(LogTemp, Warning, TEXT("Colosseum: no hair %s (ue/build.sh gladiators); the painted scalp alone"), GroomPath);
		return;
	}
	USceneComponent* C = NewObject<USceneComponent>(this, GroomClass);
	C->SetupAttachment(RootComponent);
	C->SetUsingAbsoluteLocation(true);
	C->SetUsingAbsoluteRotation(true);
	C->SetUsingAbsoluteScale(true);
	// Registered before it is given its groom: given the groom first, the component set itself up and nothing
	// was ever drawn.
	C->RegisterComponent();
	// each group's strands as wide as hair reads at a few metres, thinner at the tips, and never thinner than a
	// pixel (as the level's grooms on Hadrian and the guards are set, ue/scripts/emperor.py: the file's own
	// width is a real hair's, which all but vanishes)
	int32 Groups = 0;
	if (FArrayProperty* Descs = FindFProperty<FArrayProperty>(GroomClass, TEXT("GroomGroupsDesc")))
	{
		if (const FStructProperty* Inner = CastField<FStructProperty>(Descs->Inner))
		{
			FScriptArrayHelper Helper(Descs, Descs->ContainerPtrToValuePtr<void>(C));
			if (Helper.Num() == 0)
			{
				Helper.AddValue();      // our grooms have one group; the component keeps a description of the right count
			}
			auto SetFloat = [Inner](void* Desc, const TCHAR* Name, float Value)
			{
				if (const FFloatProperty* F = FindFProperty<FFloatProperty>(Inner->Struct, Name)) { F->SetPropertyValue_InContainer(Desc, Value); }
			};
			auto SetBool = [Inner](void* Desc, const TCHAR* Name, bool bValue)
			{
				if (const FBoolProperty* B = FindFProperty<FBoolProperty>(Inner->Struct, Name)) { B->SetPropertyValue_InContainer(Desc, bValue); }
			};
			for (Groups = 0; Groups < Helper.Num(); ++Groups)
			{
				void* Desc = Helper.GetRawPtr(Groups);
				SetFloat(Desc, TEXT("HairWidth"), StrandWidth);
				SetBool(Desc, TEXT("HairWidth_Override"), true);
				SetFloat(Desc, TEXT("HairTipScale"), 0.5f);
				SetBool(Desc, TEXT("HairTipScale_Override"), true);
				SetBool(Desc, TEXT("bUseStableRasterization"), true);
				SetBool(Desc, TEXT("bUseStableRasterization_Override"), true);
			}
		}
	}
	struct FSetGroomArgs { UObject* Asset; } Args{Groom};
	C->ProcessEvent(SetGroom, &Args);
	C->MarkRenderStateDirty();
	HeadHair.Add(C);
	UE_LOG(LogTemp, Display, TEXT("Colosseum: figure %d hair %s: %d groups, registered %d"), Index, *Groom->GetName(), Groups, C->IsRegistered() ? 1 : 0);
}

void AGhostGladiator::Puff(const FVector& At, float Size, float Life)
{
	// the oldest disc is taken (one not in use first)
	int32 Pick = INDEX_NONE;
	for (int32 i = 0; i < PuffQuads.Num(); ++i)
	{
		if (PuffAge[i] < 0.0f) { Pick = i; break; }
		if (Pick == INDEX_NONE || PuffAge[i] / PuffLife[i] > PuffAge[Pick] / PuffLife[Pick]) { Pick = i; }
	}
	if (Pick == INDEX_NONE)
	{
		return;
	}
	PuffAge[Pick] = 0.0f;
	PuffLife[Pick] = Life;
	PuffSize[Pick] = Size;
	PuffAt[Pick] = At;
	PuffQuads[Pick]->SetCustomPrimitiveDataFloat(1, FMath::Frac(0.137f * (Pick + 1) + 0.61f * Index + 0.001f * float(At.X)));
}

void AGhostGladiator::TickPuffs(float DeltaSeconds, const AColosseumArena::FSkel& S)
{
	if (PuffQuads.IsEmpty() || DeltaSeconds <= 0.0f)
	{
		return;
	}
	const float Speed = float(FVector::Dist2D(S.Pelvis, WasPelvis)) / DeltaSeconds;
	for (int32 s = 0; s < 2; ++s)
	{
		if (S.Planted[s] && !bWasPlanted[s] && Speed > 170.0f && Speed < 1500.0f)
		{
			Puff(FVector(S.Ball[s].X, S.Ball[s].Y, S.Pos.Z), 30.0f + 0.03f * Speed, 0.7f);      // a foot lands at a run
		}
		bWasPlanted[s] = S.Planted[s];
	}
	if (S.Balance == 3 && WasBalance != 3)
	{
		// down: the sand goes up round hips and shoulders
		Puff(FVector(S.Pelvis.X, S.Pelvis.Y, S.Pos.Z), 85.0f, 1.1f);
		Puff(FVector(S.Chest.X, S.Chest.Y, S.Pos.Z), 70.0f, 0.95f);
	}
	WasBalance = S.Balance;
	WasPelvis = S.Pelvis;
	const APlayerCameraManager* Camera = UGameplayStatics::GetPlayerCameraManager(this, 0);
	const FVector Eye = Camera ? Camera->GetCameraLocation() : S.Pos + FVector(0.0, 0.0, 300.0);
	for (int32 i = 0; i < PuffQuads.Num(); ++i)
	{
		if (PuffAge[i] < 0.0f)
		{
			continue;
		}
		PuffAge[i] += DeltaSeconds;
		const float T = PuffAge[i] / PuffLife[i];
		UStaticMeshComponent* Q = PuffQuads[i];
		if (T >= 1.0f)
		{
			PuffAge[i] = -1.0f;
			Q->SetVisibility(false);
			continue;
		}
		// it swells fast and then slowly, rises a hand's breadth, thins out
		const float Grow = FMath::Sqrt(T);
		const float Size = PuffSize[i] * (0.45f + 1.0f * Grow);
		const FVector At = PuffAt[i] + Up * (0.22f * Size + 8.0f * T);
		const FVector ToEye = (Eye - At).GetSafeNormal();
		Q->SetWorldTransform(FTransform(FRotationMatrix::MakeFromZX(ToEye, Up).ToQuat(), At, FVector(Size / 100.0f)));
		Q->SetCustomPrimitiveDataFloat(0, 0.42f * FMath::Min(T * 8.0f, 1.0f) * FMath::Square(1.0f - T));
		Q->SetVisibility(true);
	}
}

void AGhostGladiator::SetBuild(float Trunk, float Arms, float Legs)
{
	const int32 N = RefCS.Num();
	Girth.Init(FVector::OneVector, N);
	TArray<float> Across;
	TArray<FVector> Along;
	Across.Init(1.0f, N);
	Along.Init(FVector::ZeroVector, N);
	for (int32 i = 0; i < N; ++i)       // parents come before their children
	{
		float Own = -1.0f;
		int32 Next = INDEX_NONE;
		switch (Role[i])
		{
		case RPelvis: Own = Trunk; Next = Spine[0]; break;
		case RSpine:
		{
			int32 k = 0;
			while (k < 5 && Spine[k] != i) ++k;
			Own = Trunk; Next = k < 4 ? Spine[k + 1] : Neck[0];
			break;
		}
		case RClav: Own = Trunk; Next = Arm[Clav[1] == i ? 1 : 0].A; break;
		case RUpper: Own = Arms; Next = Arm[Arm[1].A == i ? 1 : 0].B; break;
		case RLower: Own = Arms; Next = Arm[Arm[1].B == i ? 1 : 0].C; break;
		case RThigh: Own = Legs; Next = Leg[Leg[1].A == i ? 1 : 0].B; break;
		case RCalf: Own = Legs; Next = Leg[Leg[1].B == i ? 1 : 0].C; break;
		// head, hands and feet as modelled, with all that hangs on them: the helmet's fit, the grip, the ground
		case RNeck: case RHead: case RHand: case RFoot: case RBall: Own = 1.0f; break;
		default: break;
		}
		if (Own >= 0.0f)
		{
			Across[i] = Own;
			Along[i] = Next != INDEX_NONE ? (RefCS[Next].GetLocation() - RefCS[i].GetLocation()).GetSafeNormal() : FVector::ZeroVector;
		}
		else if (Parent[i] != INDEX_NONE)
		{
			Across[i] = Across[Parent[i]];      // twist and corrective bones go with the bone they belong to
			Along[i] = Along[Parent[i]];
		}
		if (!FMath::IsNearlyEqual(Across[i], 1.0f))
		{
			Girth[i] = FVector(Across[i]);
			const FVector L = RefCS[i].GetRotation().UnrotateVector(Along[i]).GetAbs();
			const int32 Axis = L.X > L.Y ? (L.X > L.Z ? 0 : 2) : (L.Y > L.Z ? 1 : 2);
			if (L[Axis] > 0.8)
			{
				Girth[i][Axis] = 1.0;       // no longer or shorter: only fuller or leaner
			}
		}
	}
	KitGirth.SetNum(KitBones.Num());
	for (int32 k = 0; k < KitBones.Num(); ++k)
	{
		KitGirth[k] = Across[KitBones[k]];
	}
}

void AGhostGladiator::SetLook(AColosseumArena::EKind Kind, int32 Seed)
{
	// Eight men (reference/gladiator_kit.md): tanned, none alike. The skin's tint multiplies one texture's tone; body
	// hair, beard and sweat are amounts of the masks in it; the cloth's dye is the loincloth's, the plume's the
	// crest's and feathers'; a tinned helmet is silver-white where the others are bronze.
	struct FMan
	{
		FLinearColor Skin; float Hair, Beard, Sweat; bool bScarA, bScarB; FLinearColor HairColor;
		float Trunk, Arms, Legs; FLinearColor Cloth, Plume; float Tinned; int32 Shield; float Age;
	};
	const FLinearColor Dark(0.030f, 0.022f, 0.017f), Black(0.016f, 0.014f, 0.013f), Brown(0.055f, 0.036f, 0.022f);
	const FLinearColor White(0.80f, 0.76f, 0.66f), Grey(0.66f, 0.64f, 0.58f), Madder(0.40f, 0.095f, 0.065f), Saffron(0.62f, 0.42f, 0.13f);
	const FLinearColor PlumeRed(0.32f, 0.03f, 0.02f), PlumeWhite(0.85f, 0.83f, 0.78f), PlumeDark(0.05f, 0.04f, 0.035f), PlumeFeatherRed(0.50f, 0.07f, 0.05f);
	static const int32 NumMen = 8;
	const FMan Men[NumMen] = {
		{FLinearColor(0.90f, 0.86f, 0.82f), 0.55f, 0.50f, 0.70f, true, false, Dark, 1.035f, 1.030f, 1.020f, White, PlumeRed, 0.0f, 0, 0.50f},          // murmillo
		{FLinearColor(0.74f, 0.69f, 0.64f), 0.85f, 0.90f, 0.60f, false, false, Black, 0.985f, 0.980f, 0.990f, White, PlumeWhite, 0.85f, 5, 0.45f},     // thraex
		// (the retiarius, bare-chested and bare-headed, the one the film comes closest to: palest, hairless, the most
		// sweat-glossed and the slightest of the eight, his chest read as a woman's at 66 s; now tanned like the rest,
		// with some body hair, less gloss and the build of a lean fighter)
		{FLinearColor(0.88f, 0.83f, 0.78f), 0.75f, 0.45f, 0.55f, false, true, Brown, 1.000f, 1.015f, 0.990f, White, PlumeWhite, 0.0f, 0, 0.55f},       // retiarius
		{FLinearColor(0.84f, 0.79f, 0.74f), 0.60f, 0.00f, 0.70f, true, true, Black, 1.050f, 1.045f, 1.030f, Madder, PlumeWhite, 0.0f, 2, 0.40f},       // secutor
		{FLinearColor(0.66f, 0.61f, 0.57f), 0.40f, 0.60f, 0.60f, false, false, Black, 1.000f, 1.010f, 1.000f, Grey, PlumeFeatherRed, 0.0f, 0, 0.50f},  // hoplomachus
		{FLinearColor(1.00f, 0.97f, 0.94f), 0.75f, 0.20f, 0.75f, false, true, Dark, 1.040f, 1.020f, 1.035f, Saffron, PlumeDark, 0.85f, 1, 0.60f},      // murmillo
		{FLinearColor(0.86f, 0.82f, 0.78f), 0.50f, 0.70f, 0.65f, true, false, Brown, 0.990f, 1.000f, 0.985f, White, PlumeWhite, 0.0f, 3, 0.50f},       // provocator
		{FLinearColor(0.78f, 0.73f, 0.69f), 0.65f, 0.00f, 0.70f, false, false, Black, 1.020f, 1.030f, 1.010f, Grey, PlumeFeatherRed, 0.0f, 4, 0.45f},  // provocator
	};
	const FMan& M = Men[((Seed % NumMen) + NumMen) % NumMen];
	KitKind = Kind;
	SetBuild(M.Trunk, M.Arms, M.Legs);
	if (Kind == AColosseumArena::EKind::Retiarius && HeadHair.IsEmpty())
	{
		// the one bare head: cropped hair, beard growth and brows as strands
		AddHeadHair(TEXT("/Game/Runtime/Gladiators/Look/GR_Glad_Hair.GR_Glad_Hair"), 0.024f);
		AddHeadHair(TEXT("/Game/Runtime/Gladiators/Look/GR_Glad_Brows.GR_Glad_Brows"), 0.013f);
	}

	// a solid body in the sun: it casts and takes shadows, and is in the ray-traced scene; nothing of the ghost's
	// nearest-surface drawing
	for (UPrimitiveComponent* P : GetPrimitives())
	{
		// (Tried and measured: leaving what hugs a limb out of the shadows and the ray-traced scene made the frame
		// no shorter, 15.28 against 15.25 ms, so every piece casts.)
		P->SetCastShadow(true);
		P->bCastContactShadow = true;
		P->SetVisibleInRayTracing(true);
		P->SetRenderCustomDepth(false);
		P->MarkRenderStateDirty();
	}

	LookMaterials.Reset();
	auto Dynamic = [this](UMaterialInterface* Base)
	{
		UMaterialInstanceDynamic* D = UMaterialInstanceDynamic::Create(Base, this);
		LookMaterials.Add(D);
		return D;
	};
	// the body: each slot's own material (eyes, teeth, lashes as built), the two skins made this man's
	if (const USkinnedAsset* Asset = Body->GetSkinnedAsset())
	{
		const TArray<FSkeletalMaterial>& Mats = Asset->GetMaterials();
		for (int32 i = 0; i < Mats.Num(); ++i)
		{
			UMaterialInterface* Base = Mats[i].MaterialInterface;
			const FString Slot = Mats[i].MaterialSlotName.ToString();
			if (Base && Slot.StartsWith(TEXT("Skin")))
			{
				UMaterialInstanceDynamic* D = Dynamic(Base);
				const bool bHead = Slot.Contains(TEXT("Head"));
				D->SetVectorParameterValue(TEXT("Tint"), M.Skin);
				D->SetVectorParameterValue(TEXT("HairColor"), M.HairColor);
				D->SetScalarParameterValue(TEXT("Hair"), bHead ? 2.5f : 1.6f * M.Hair);     // the scalp: cropped hair on every man
				D->SetScalarParameterValue(TEXT("Beard"), M.Beard);
				D->SetScalarParameterValue(TEXT("Sweat"), M.Sweat);
				D->SetScalarParameterValue(TEXT("ScarA"), M.bScarA ? 1.0f : 0.0f);
				D->SetScalarParameterValue(TEXT("ScarB"), M.bScarB ? 1.0f : 0.0f);
				Body->SetMaterial(i, D);
			}
			else
			{
#if PLATFORM_WASM
				// The web cook leaves out the MetaHuman eye and teeth materials (tools/web_package.sh -NEVERCOOKDIR, about
				// 5 MB of textures), so these slots cook empty: the plain web eye and teeth the emperor and the guards wear
				// on the web (ue/scripts/web_arch.py web_looks) take their place
				if (!Base && (Slot.StartsWith(TEXT("Eye")) || Slot.StartsWith(TEXT("Teeth"))))
				{
					Base = Slot.StartsWith(TEXT("Teeth"))
						? LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Web/Characters/M_WebTeeth.M_WebTeeth"))
						: LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Web/Characters/M_WebEye.M_WebEye"));
				}
#endif
				Body->SetMaterial(i, Base);
			}
		}
	}
	// the kit: each slot's own material, one dynamic copy a man (a helmet's bronze apart: it may be tinned)
	TMap<FName, UMaterialInstanceDynamic*> Made;
	for (UPrimitiveComponent* P : GetPrimitives())
	{
		UStaticMeshComponent* C = Cast<UStaticMeshComponent>(P);
		const UStaticMesh* Mesh = C ? C->GetStaticMesh().Get() : nullptr;
		if (!Mesh)
		{
			continue;
		}
		const bool bHelmet = Mesh->GetName().Contains(TEXT("Helmet"));
		const TArray<FStaticMaterial>& Mats = Mesh->GetStaticMaterials();
		for (int32 i = 0; i < Mats.Num(); ++i)
		{
			UMaterialInterface* Base = Mats[i].MaterialInterface;
			if (!Base)
			{
				continue;
			}
			const FString Slot = Mats[i].MaterialSlotName.ToString();
			const FName Key(*(Base->GetName() + (bHelmet ? TEXT("+helmet") : TEXT(""))));
			UMaterialInstanceDynamic* D = Made.FindRef(Key);
			if (!D)
			{
				D = Dynamic(Base);
				Made.Add(Key, D);
				if (Slot.StartsWith(TEXT("Bronze")) || Slot.StartsWith(TEXT("Iron")) || Slot.StartsWith(TEXT("Lead")) || Slot.StartsWith(TEXT("Belt")))
				{
					D->SetScalarParameterValue(TEXT("Seed"), 0.37f * Seed + 0.11f);     // each man's hammer marks and stains his own
					D->SetScalarParameterValue(TEXT("Age"), M.Age);
					D->SetScalarParameterValue(TEXT("Tinned"), bHelmet ? M.Tinned : 0.0f);
				}
				else if (Slot.StartsWith(TEXT("Steel")))
				{
					D->SetScalarParameterValue(TEXT("Seed"), 0.37f * Seed + 0.11f);     // a blade's polished bevels: kept bright
					D->SetScalarParameterValue(TEXT("Age"), 0.35f * M.Age);
				}
				else if (Slot.StartsWith(TEXT("Linen")))
				{
					D->SetVectorParameterValue(TEXT("Tint"), M.Cloth);
				}
				else if (Slot.StartsWith(TEXT("Feather")) || Slot.StartsWith(TEXT("Horsehair")))
				{
					D->SetVectorParameterValue(TEXT("Tint"), M.Plume);
				}
				else if (Slot.StartsWith(TEXT("ShieldFace")))
				{
					const FString Path = FString::Printf(TEXT("/Game/Runtime/Gladiators/Look/T_Glad_Shield%d_C.T_Glad_Shield%d_C"), M.Shield, M.Shield);
					if (UTexture* Design = LoadObject<UTexture>(nullptr, *Path, nullptr, LOAD_NoWarn | LOAD_Quiet))
					{
						D->SetTextureParameterValue(TEXT("Design"), Design);
					}
					D->SetScalarParameterValue(TEXT("Wear"), 0.35f + 0.1f * (Seed % 3));
				}
			}
			C->SetMaterial(i, D);
		}
	}
	// Sand kicked up: five discs a man. Off unless -ColosseumSandPuffs is given: in the film renders of 2026-12-16
	// no puff could be seen at any landing or fall, so the effect is unproven and is not part of the default look.
	UMaterialInterface* DustMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/Runtime/Gladiators/Look/M_Glad_Dust.M_Glad_Dust"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	if (DustMaterial && Plane && PuffQuads.IsEmpty() && FParse::Param(FCommandLine::Get(), TEXT("ColosseumSandPuffs")))
	{
		for (int32 i = 0; i < 5; ++i)
		{
			UStaticMeshComponent* Q = NewObject<UStaticMeshComponent>(this);
			Q->SetStaticMesh(Plane);
			Q->SetMaterial(0, DustMaterial);
			Q->SetupAttachment(RootComponent);
			Q->SetUsingAbsoluteLocation(true);
			Q->SetUsingAbsoluteRotation(true);
			Q->SetUsingAbsoluteScale(true);
			Q->SetCastShadow(false);
			Q->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Q->bAffectDistanceFieldLighting = false;
			Q->SetVisibleInRayTracing(false);
			Q->SetVisibility(false);
			Q->RegisterComponent();
			PuffQuads.Add(Q);
		}
		PuffAge.Init(-1.0f, PuffQuads.Num());
		PuffLife.Init(1.0f, PuffQuads.Num());
		PuffSize.Init(30.0f, PuffQuads.Num());
		PuffAt.Init(FVector::ZeroVector, PuffQuads.Num());
	}
	UE_LOG(LogTemp, Display, TEXT("Colosseum: figure %d dressed as a living man: %d materials, build %.3f/%.3f/%.3f"), Index, LookMaterials.Num(), M.Trunk, M.Arms, M.Legs);
}

void AGhostGladiator::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	AColosseumArena::FSkel S;
	if (!Arena.IsValid() || !Arena->GetSkel(Index, S) || RefCS.IsEmpty())
	{
		return;
	}
	LastSkel = S;
	LastDelta = DeltaSeconds;
	if (PhysRig)
	{
		// the pose is the rig's target: eased, solved onto the bones as any pose is, its bodies put on those bones; the
		// bones are drawn once the physics step has run, each carried by its body (PhysPost)
		AColosseumArena::FSkel T = S;
		SmoothTarget(T, DeltaSeconds);
		LastSkel = T;
		Solve(T);
		PhysCS = CS;
		PhysC2W = ComponentToWorld;
		PhysShieldT = Shield ? Shield->GetComponentTransform() : FTransform::Identity;
		PhysWeaponT = Weapon ? Weapon->GetComponentTransform() : FTransform::Identity;
		AColosseumArena::FSkel D;
		DrawnJoints(T, D);
		static const bool bRawLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumRunLog"));
		if (bRawLog)
		{
			// (the target as the bodies are driven to it, for measuring its own motion: RawLog, as BodyLog is what is drawn)
			UE_LOG(LogTemp, Display, TEXT("RawLog t=%.3f fig %d sc %.3f %.3f %.3f h0 %.3f %.3f %.3f e0 %.3f %.3f %.3f h1 %.3f %.3f %.3f sf %.4f %.4f %.4f su %.4f %.4f %.4f"),
				Arena->GetClock(), Index, D.ShieldC.X, D.ShieldC.Y, D.ShieldC.Z, D.Hand[0].X, D.Hand[0].Y, D.Hand[0].Z, D.Elbow[0].X, D.Elbow[0].Y, D.Elbow[0].Z,
				D.Hand[1].X, D.Hand[1].Y, D.Hand[1].Z, T.ShieldF.X, T.ShieldF.Y, T.ShieldF.Z, T.ShieldU.X, T.ShieldU.Y, T.ShieldU.Z);
		}
		PhysRig->SetWrists(ComponentToWorld.TransformPosition(CS[Arm[0].C].GetLocation()), ComponentToWorld.TransformPosition(CS[Arm[1].C].GetLocation()));
		PhysRig->Drive(T, D, DeltaSeconds, Arena->GetClock(), Arena->GetFightKey(Index), Arena->IsLandingBlow(Index));
		return;
	}
	Solve(S);
	TickPuffs(DeltaSeconds, S);
	FitClock += DeltaSeconds;
	LogBody();
}

void AGhostGladiator::PhysPost(float DeltaSeconds)
{
	if (!PhysRig || !Arena.IsValid() || RefCS.IsEmpty())
	{
		return;
	}
	AColosseumArena::FSkel S = LastSkel;
	PhysRig->Read(S);
	// every bone carried by its body, straight: a bone of a body moved as the body has moved off its target, the rest
	// (fingers, twist and face bones) kept where they were on their parents; so what is drawn is where the bodies are,
	// the fists on the grips they are locked to
	const TArray<FTransform>& DlBody = PhysRig->GetDelta();
	// (each arm's upper arm and forearm drawn without their bodies' roll about their own length: a capsule rolls freely
	// about its axis, rubbed round by his own board or carried round by the fist locked to it, and the bone carried with
	// it wrung the elbow by up to 180 degrees and the wrist back against it (the shield arms, up to 1000 frames past 30
	// degrees); and a fist that holds nothing drawn with its forearm, as the pose has it, not with its own body, which
	// nothing holds and which flopped up to 110 degrees off at the wrist)
	TArray<FTransform> Dl = DlBody;
	{
		using R = UGladiatorPhysRig;
		const TArray<FTransform>& Tg0 = PhysRig->GetTarget();
		for (int32 s = 0; s < 2; ++s)
		{
			const int32 Lim[2] = {R::BUpper0 + s, R::BFore0 + s};
			// (the bones' own lines, as the target has them: shoulder to elbow, elbow to wrist)
			if (PhysCS.Num() != RefCS.Num() || !PhysCS.IsValidIndex(Arm[s].C))
			{
				continue;
			}
			auto At = [&](int32 i) { return PhysC2W.TransformPosition(PhysCS[i].GetLocation()); };
			const FVector Ends[2][2] = {{At(Arm[s].A), At(Arm[s].B)}, {At(Arm[s].B), At(Arm[s].C)}};
			for (int32 k = 0; k < 2; ++k)
			{
				const int32 B = Lim[k];
				if (!Dl.IsValidIndex(B) || !Tg0.IsValidIndex(B))
				{
					continue;
				}
				const FVector Axis = (Ends[k][1] - Ends[k][0]).GetSafeNormal();
				if (Axis.IsNearlyZero())
				{
					continue;
				}
				FQuat Sw, Tw;
				Dl[B].GetRotation().ToSwingTwist(Axis, Sw, Tw);
				// (turned about the body's own root, where it is jointed to the bone above, which stays where it was)
				const FVector Root = Ends[k][0];
				const FVector Was = Dl[B].TransformPosition(Root);
				Dl[B].SetRotation(Sw.GetNormalized());
				Dl[B].SetTranslation(Dl[B].GetTranslation() + (Was - Dl[B].TransformPosition(Root)));
			}
			if (EmptyFist(LastSkel, s) && Dl.IsValidIndex(R::BFist0 + s))
			{
				Dl[R::BFist0 + s] = Dl[R::BFore0 + s];
			}
		}
	}
	const int32 NB = RefCS.Num();
	float JointGap = 0.0f, JointGap2 = 0.0f;
	int32 GapBodies = 0;
	if (PhysCS.Num() == NB && CS.Num() == NB)
	{
		const TArray<FTransform>& Tg = PhysRig->GetTarget();
		// each bone as the rig's joints are: standing, live (the target bone moved as its body moved); falling and lying,
		// kept where it was on its body when he went down; rising, following back there as the joints do (critically
		// damped at 2 Hz, the rig's own step), so a drawn bone stays on the bone it hangs from throughout
		const int32 Bal = LastSkel.Balance;
		const int32 Phase = Bal < 2 ? 0 : Bal < 4 ? 1 : 2;
		DownRel.SetNum(NB);
		DownRelP.SetNum(NB);
		TArray<FTransform> LiveT, DrawnT;
		LiveT.Init(FTransform::Identity, NB);
		DrawnT.Init(FTransform::Identity, NB);
		DownVel.SetNum(NB);
		DownVelP.SetNum(NB);
		const float W2 = 2.0f * UE_PI * 2.0f, Ex = FMath::Exp(-W2 * DeltaSeconds);
		auto Follow = [&](FTransform& Rel, FVector& V, const FTransform& To)
		{
			const FVector E = Rel.GetLocation() - To.GetLocation();
			const FVector C = V + E * W2;
			Rel.SetLocation(To.GetLocation() + (E + C * DeltaSeconds) * Ex);
			V = (V - C * (W2 * DeltaSeconds)) * Ex;
			Rel.SetRotation(FQuat::Slerp(To.GetRotation(), Rel.GetRotation(), double(Ex)).GetNormalized());
		};
		auto Drawn = [&](const FTransform& Live, const FTransform& Rel, int32 B) -> FTransform
		{
			return Phase == 0 || !Tg.IsValidIndex(B) ? Live : Rel * (Tg[B] * Dl[B]);
		};
		for (int32 i = 0; i < NB; ++i)
		{
			const int32 B = BodyOfBone(i);
			const int32 Pa = Parent[i];
			if (B >= 0)
			{
				const FTransform W = PhysCS[i] * PhysC2W;
				const int32 PB = Pa == INDEX_NONE ? -1 : BodyOfBone(Pa);
				if (Tg.IsValidIndex(B) && Phase != 1)
				{
					const FTransform LiveRel = W * Tg[B].Inverse(), LiveRelP = PB >= 0 && Tg.IsValidIndex(PB) ? W * Tg[PB].Inverse() : LiveRel;
					if (Phase == 0)
					{
						DownRel[i] = LiveRel;
						DownRelP[i] = LiveRelP;
						DownVel[i] = DownVelP[i] = FVector::ZeroVector;
					}
					else
					{
						Follow(DownRel[i], DownVel[i], LiveRel);
						Follow(DownRelP[i], DownVelP[i], LiveRelP);
					}
				}
				const FTransform D = Drawn(W * Dl[B], DownRel[i], B);
				CS[i] = D.GetRelativeTransform(PhysC2W);
				// (a forearm turned about its own line to sit on the drawn upper arm as the pose has it on the pose's: the
				// elbow is a hinge, but the two bodies, each swung its own way off its target, put the forearm up to 120
				// degrees round off the upper arm's hinge)
				for (int32 s = 0; s < 2; ++s)
				{
					if (i == Arm[s].B && CS.IsValidIndex(Arm[s].A) && PhysCS.IsValidIndex(i))
					{
						const float Dg = FMath::UnwindDegrees(ElbowTwist(PhysCS, s) - ElbowTwist(CS, s));
						const FVector Fore = RefCS[i].GetRotation().Inverse().RotateVector(RefCS[Arm[s].C].GetLocation() - RefCS[i].GetLocation()).GetSafeNormal();
						const FVector Axis = CS[i].GetRotation().RotateVector(Fore);
						CS[i].SetRotation((FQuat(Axis, FMath::DegreesToRadians(Dg)) * CS[i].GetRotation()).GetNormalized());
					}
					// (a fist that holds no grip on the drawn forearm exactly as the pose has it on the pose's)
					if (i == Arm[s].C && EmptyFist(LastSkel, s) && CS.IsValidIndex(Arm[s].B) && PhysCS.IsValidIndex(i))
					{
						CS[i] = PhysCS[i].GetRelativeTransform(PhysCS[Arm[s].B]) * CS[Arm[s].B];
					}
				}
				LiveT[i] = W * Dl[B];
				DrawnT[i] = D;
				// (how far the joints have let a bone come off the body it hangs from, for the log)
				if (PB >= 0 && PB != B)
				{
					const float G = float(FVector::Dist(D.GetLocation(), Drawn(W * Dl[PB], DownRelP[i], PB).GetLocation()));
					if (G > JointGap)
					{
						JointGap2 = JointGap;
						JointGap = G;
						GapBodies = PB * 100 + B;
					}
					else
					{
						JointGap2 = FMath::Max(JointGap2, G);
					}
				}
			}
			else if (Pa != INDEX_NONE)
			{
				CS[i] = PhysCS[i].GetRelativeTransform(PhysCS[Pa]) * CS[Pa];
			}
			else
			{
				CS[i] = PhysCS[i];
			}
		}
		// (the pose logged as drawn: down and rising, each joint moved as the bone it lies on is drawn off where the live
		// pose would have it)
		if (Phase != 0)
		{
			auto P = [&](int32 i, FVector& X)
			{
				if (i != INDEX_NONE && BodyOfBone(i) >= 0)
				{
					X = DrawnT[i].TransformPosition(LiveT[i].InverseTransformPosition(X));
				}
			};
			auto V = [&](int32 i, FVector& X)
			{
				if (i != INDEX_NONE && BodyOfBone(i) >= 0)
				{
					X = DrawnT[i].TransformVectorNoScale(LiveT[i].InverseTransformVectorNoScale(X));
				}
			};
			for (int32 s = 0; s < 2; ++s)
			{
				P(Arm[s].A, S.Sh[s]);
				P(Arm[s].B, S.Elbow[s]);
				V(Arm[s].B, S.ArmSide[s]);
				P(Leg[s].A, S.Hip[s]);
				P(Leg[s].B, S.Knee[s]);
				V(Leg[s].B, S.LegSide[s]);
				P(Leg[s].C, S.Ankle[s]);
				P(Leg[s].C, S.Toe[s]);
				P(Ball[s] != INDEX_NONE ? Ball[s] : Leg[s].C, S.Ball[s]);
			}
			P(Pelvis, S.Pelvis);
			P(Pelvis, S.Waist);
			P(Pelvis, S.Chest);
			V(Pelvis, S.Spine);
			V(Pelvis, S.Rs);
			V(Pelvis, S.Fs);
			P(Neck[0], S.Neck);
			P(Head, S.Head);
			V(Head, S.HeadUp);
		}
		ComponentToWorld = PhysC2W;
		WritePose();
		// (the board and the weapon where their bodies are, down and rising too: carried with the drawn fist instead,
		// whose frozen hold on its body turns it by up to tens of degrees, they went 25 to 37 cm under the sand)
		if (Weapon)
		{
			Weapon->SetWorldTransform(PhysWeaponT * Dl[UGladiatorPhysRig::BWeapon]);
		}
		if (Shield)
		{
			Shield->SetWorldTransform(PhysShieldT * Dl[UGladiatorPhysRig::BShield]);
		}
		// (and the pose logged as drawn: the board and the blade where they are drawn, the hands at the drawn fists)
		for (int32 s = 0; s < 2; ++s)
		{
			S.Hand[s] = ComponentToWorld.TransformPosition(CS[Arm[s].C].TransformPosition(FistLocalPos[s]));
		}
		if (Shield)
		{
			const FTransform Sh = Shield->GetComponentTransform();
			S.ShieldC = Sh.GetLocation();
			S.ShieldF = Sh.GetUnitAxis(EAxis::X);
			S.ShieldU = Sh.GetUnitAxis(EAxis::Z);
			S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
		}
		if (Weapon)
		{
			const FTransform Wp = Weapon->GetComponentTransform();
			S.Blade = Wp.GetUnitAxis(EAxis::X);
			S.BladeEdge = bCurvedWeapon ? -Wp.GetUnitAxis(EAxis::Z) : Wp.GetUnitAxis(EAxis::Y);
		}
	}
	LastSkel = S;
	// -ColosseumRunLog: the pose as the bodies left it (PhysLog, as SkelLog has the arena's)
	static const bool bPhysLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumRunLog"));
	if (bPhysLog)
	{
		FString Sk = FString::Printf(TEXT("PhysLog t=%.3f fig %d"), Arena->GetClock(), Index);
		const TPair<const TCHAR*, FVector> Joint[] = {{TEXT("hd"), S.Head}, {TEXT("hu"), S.HeadUp}, {TEXT("fs"), S.Fs}, {TEXT("rs"), S.Rs}, {TEXT("pv"), S.Pelvis},
			{TEXT("ch"), S.Chest}, {TEXT("sp"), S.Spine}, {TEXT("s0"), S.Sh[0]}, {TEXT("s1"), S.Sh[1]}, {TEXT("e0"), S.Elbow[0]}, {TEXT("e1"), S.Elbow[1]},
			{TEXT("h0"), S.Hand[0]}, {TEXT("h1"), S.Hand[1]}, {TEXT("p0"), S.Hip[0]}, {TEXT("p1"), S.Hip[1]}, {TEXT("k0"), S.Knee[0]}, {TEXT("k1"), S.Knee[1]},
			{TEXT("a0"), S.Ankle[0]}, {TEXT("a1"), S.Ankle[1]}, {TEXT("t0"), S.Toe[0]}, {TEXT("t1"), S.Toe[1]}, {TEXT("bl"), S.Blade}, {TEXT("be"), S.BladeEdge},
			{TEXT("sc"), S.ShieldC}, {TEXT("su"), S.ShieldU}, {TEXT("sf"), S.ShieldF}};
		for (const TPair<const TCHAR*, FVector>& Pt : Joint)
		{
			Sk += FString::Printf(TEXT(" %s %.2f %.2f %.2f"), Pt.Key, Pt.Value.X, Pt.Value.Y, Pt.Value.Z);
		}
		// (and the bodies' own bones: the drawn joints the bodies were put on, where the bodies have taken them)
		AColosseumArena::FSkel Bn = PhysRig->GetOnBones();
		PhysRig->Read(Bn);
		const TPair<const TCHAR*, FVector> Bone[] = {{TEXT("bhd"), Bn.Head}, {TEXT("bpv"), Bn.Pelvis}, {TEXT("bs0"), Bn.Sh[0]}, {TEXT("bs1"), Bn.Sh[1]},
			{TEXT("be0"), Bn.Elbow[0]}, {TEXT("be1"), Bn.Elbow[1]}, {TEXT("bh0"), Bn.Hand[0]}, {TEXT("bh1"), Bn.Hand[1]}, {TEXT("bp0"), Bn.Hip[0]}, {TEXT("bp1"), Bn.Hip[1]},
			{TEXT("bk0"), Bn.Knee[0]}, {TEXT("bk1"), Bn.Knee[1]}, {TEXT("ba0"), Bn.Ankle[0]}, {TEXT("ba1"), Bn.Ankle[1]}};
		for (const TPair<const TCHAR*, FVector>& Pt : Bone)
		{
			Sk += FString::Printf(TEXT(" %s %.2f %.2f %.2f"), Pt.Key, Pt.Value.X, Pt.Value.Y, Pt.Value.Z);
		}
		Sk += FString::Printf(TEXT(" jg %.2f %d %.2f rp %d"), JointGap, GapBodies, JointGap2, PhysRig->IsReplaying() ? 1 : 0);
		UE_LOG(LogTemp, Display, TEXT("%s"), *Sk);
	}
	TickPuffs(DeltaSeconds, S);
	FitClock += DeltaSeconds;
	LogBody();
}

void AGhostGladiator::DrawnJoints(const AColosseumArena::FSkel& S, AColosseumArena::FSkel& D) const
{
	// The mesh's bones do not lie on the arena's joints: its shoulders and head some 8 cm behind them, its knees where
	// its own legs bend. The physics bodies are put on the bones as this pose has just been drawn (Solve(S)), and the
	// bones are then carried by them, so that what the solver keeps apart is kept apart as drawn.
	D = S;
	auto W = [&](int32 B) { return ComponentToWorld.TransformPosition(CS[B].GetLocation()); };
	FVector ShOff = FVector::ZeroVector;
	for (int32 s = 0; s < 2; ++s)
	{
		D.Sh[s] = W(Arm[s].A);
		D.Elbow[s] = W(Arm[s].B);
		D.Hand[s] = ComponentToWorld.TransformPosition(CS[Arm[s].C].TransformPosition(FistLocalPos[s]));
		D.Hip[s] = W(Leg[s].A);
		D.Knee[s] = W(Leg[s].B);
		D.Ankle[s] = W(Leg[s].C);
		D.Toe[s] = S.Toe[s] + (D.Ankle[s] - S.Ankle[s]);
		D.Ball[s] = Ball[s] != INDEX_NONE ? W(Ball[s]) : S.Ball[s] + (D.Ankle[s] - S.Ankle[s]);   // (the drawn ball bone: the foot body lies on it)
		ShOff += 0.5 * (D.Sh[s] - S.Sh[s]);
	}
	D.Pelvis = W(Pelvis);
	D.Waist = S.Waist + (D.Pelvis - S.Pelvis);
	D.Chest = S.Chest + ShOff;
	D.Neck = Neck[0] != INDEX_NONE ? W(Neck[0]) : S.Neck + ShOff;     // (the neck's root bone: the head's body turns there)
	D.Head = W(Head);
	if (!S.bShieldDropped)
	{
		D.ShieldC = D.Hand[0] + S.ShieldF.GetSafeNormal() * 5.0f;
	}
}

bool AGhostGladiator::EmptyFist(const AColosseumArena::FSkel& S, int32 s)
{
	if (S.Kind == AColosseumArena::EKind::Retiarius)
	{
		return s == 1 && S.Net < 0.5f;
	}
	if (s == 1 && S.bWeaponLoose)
	{
		return true;      // (his weapon struck from his hand)
	}
	float BW, BH, BSag, BTh;
	return s == 0 && S.bShieldDropped && AColosseumArena::GetBoard(S.Kind, BW, BH, BSag, BTh);
}

int32 AGhostGladiator::BodyOfBone(int32 i) const
{
	using R = UGladiatorPhysRig;
	switch (Role[i])
	{
	case RPelvis: case RSpine: case RClav: return R::BTrunk;
	case RNeck: return R::BHead;     // (the neck bends at its root, where the head's body is jointed to the trunk's)
	case RHead: return R::BHead;
	case RUpper: return R::BUpper0 + (Arm[1].A == i ? 1 : 0);
	case RLower: return R::BFore0 + (Arm[1].B == i ? 1 : 0);
	case RHand: return R::BFist0 + (Arm[1].C == i ? 1 : 0);
	case RThigh: return R::BThigh0 + (Leg[1].A == i ? 1 : 0);
	case RCalf: return R::BShin0 + (Leg[1].B == i ? 1 : 0);
	case RFoot: return R::BFoot0 + (Leg[1].C == i ? 1 : 0);
	case RBall: return R::BFoot0 + (Ball[1] == i ? 1 : 0);
	default: return -1;
	}
}

void AGhostGladiator::SmoothTarget(AColosseumArena::FSkel& S, float Dt)
{
	// A critically damped follow of the arena's shield hand and board, its velocity fed forward in part (FF): a steady move
	// is followed a little behind (2 (1 - FF) / w seconds), a sharp change of speed is spread over a few ticks. Solved
	// exactly over the tick, in the follow's error to the arena's pose, so it is stable at any tick rate.
	static const float Hz = [] { float V = 4.0f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumPhysSmooth="), V); return V; }();
	static const float FF = [] { float V = 0.6f; FParse::Value(FCommandLine::Get(), TEXT("ColosseumPhysSmoothFF="), V); return V; }();
	// (only a man with a board: the net fighter's left hand is on his trident)
	float BW, BH, BSag, BTh;
	if (!AColosseumArena::GetBoard(S.Kind, BW, BH, BSag, BTh))
	{
		return;
	}
	const FQuat RawQ = FRotationMatrix::MakeFromXZ(S.ShieldF, S.ShieldU).ToQuat();
	const FVector RawP = S.Hand[0];
	if (Hz <= 0.0f || Dt <= 0.0f || S.bShieldDropped || !bSmoothHave || FVector::Dist(RawP, SmoothRawP) > 60.0)
	{
		bSmoothHave = !S.bShieldDropped;
		SmoothRawP = SmoothP = RawP;
		SmoothV = FVector::ZeroVector;
		SmoothRawQ = SmoothQ = RawQ;
		SmoothW = FVector::ZeroVector;
		return;
	}
	const float W = 2.0f * UE_PI * Hz;
	const float Ex = FMath::Exp(-W * Dt);
	// the error E (follow less arena) and its rate U, driven by the arena's own rate R this tick: it settles at
	// -2 (1 - FF) R / W, critically damped
	auto Step = [&](FVector& E, FVector& U, const FVector& R)
	{
		const FVector Eq = R * (-2.0f * (1.0f - FF) / W);
		const FVector D0 = E - Eq;
		const FVector C = U + D0 * W;
		E = Eq + (D0 + C * Dt) * Ex;
		U = (U - C * (W * Dt)) * Ex;
	};
	auto Log = [](FQuat Q)
	{
		if (Q.W < 0.0)
		{
			Q = FQuat(-Q.X, -Q.Y, -Q.Z, -Q.W);
		}
		return Q.GetNormalized().ToRotationVector();
	};
	{
		const FVector R = (RawP - SmoothRawP) / Dt;
		FVector E = SmoothP - SmoothRawP;
		FVector U = SmoothV - R;
		Step(E, U, R);
		SmoothP = RawP + E;
		SmoothV = R + U;
	}
	{
		const FVector R = Log(RawQ * SmoothRawQ.Inverse()) / Dt;
		FVector E = Log(SmoothQ * SmoothRawQ.Inverse());
		FVector U = SmoothW - R;
		Step(E, U, R);
		SmoothQ = (FQuat::MakeFromRotationVector(E) * RawQ).GetNormalized();
		SmoothW = R + U;
	}
	SmoothRawP = RawP;
	SmoothRawQ = RawQ;
	// the hand and the board together (the grip stays in the fist), the board's middle with them
	const FVector Shift = SmoothP - RawP;
	S.Hand[0] = SmoothP;
	S.ShieldF = SmoothQ.GetAxisX();
	S.ShieldU = SmoothQ.GetAxisZ();
	S.ShieldR = FVector::CrossProduct(S.ShieldU, S.ShieldF).GetSafeNormal();
	S.ShieldC += Shift;
}

void AGhostGladiator::LogBody()
{
	// -ColosseumRunLog: the bones as drawn, every frame (BodyLog, beside the arena's FigLog): the pelvis, the knees
	// (the calf bones' heads), the ankles and the balls of the feet, world cm
	static const bool bRunLog = FParse::Param(FCommandLine::Get(), TEXT("ColosseumRunLog"));
	if (bRunLog)
	{
		FString Line = FString::Printf(TEXT("BodyLog t=%.3f fig %d"), Arena->GetClock(), Index);
		const TPair<const TCHAR*, int32> Bones[] = {{TEXT("pelvis"), Pelvis}, {TEXT("calf_l"), Leg[0].B}, {TEXT("calf_r"), Leg[1].B}, {TEXT("foot_l"), Leg[0].C},
			{TEXT("foot_r"), Leg[1].C}, {TEXT("ball_l"), Ball[0]}, {TEXT("ball_r"), Ball[1]}};
		for (const TPair<const TCHAR*, int32>& B : Bones)
		{
			if (CS.IsValidIndex(B.Value))
			{
				const FVector W = ComponentToWorld.TransformPosition(CS[B.Value].GetLocation());
				Line += FString::Printf(TEXT(" %s %.3f %.3f %.3f"), B.Key, W.X, W.Y, W.Z);
			}
		}
		for (int32 s = 0; s < 2; ++s)
		{
			// the fists' middles and the shoulders as drawn (the arena's hands and shoulders may lie a little off them)
			const FVector Fist = ComponentToWorld.TransformPosition(CS[Arm[s].C].TransformPosition(FistLocalPos[s]));
			const FVector Shoulder = ComponentToWorld.TransformPosition(CS[Arm[s].A].GetLocation());
			Line += FString::Printf(TEXT(" fist%d %.3f %.3f %.3f sh%d %.3f %.3f %.3f"), s, Fist.X, Fist.Y, Fist.Z, s, Shoulder.X, Shoulder.Y, Shoulder.Z);
			// (and the elbows and hips, for measuring the drawn body's clearances)
			const FVector Elbow = ComponentToWorld.TransformPosition(CS[Arm[s].B].GetLocation());
			const FVector Hip = ComponentToWorld.TransformPosition(CS[Leg[s].A].GetLocation());
			Line += FString::Printf(TEXT(" el%d %.3f %.3f %.3f hip%d %.3f %.3f %.3f"), s, Elbow.X, Elbow.Y, Elbow.Z, s, Hip.X, Hip.Y, Hip.Z);
		}
		if (CS.IsValidIndex(Head))
		{
			const FVector H = ComponentToWorld.TransformPosition(CS[Head].GetLocation());
			Line += FString::Printf(TEXT(" head %.3f %.3f %.3f"), H.X, H.Y, H.Z);
		}
		if (Weapon)
		{
			// the weapon as drawn: its grip's middle and its axes (X along it, Y and Z across)
			const FTransform T = Weapon->GetComponentTransform();
			const FVector C = T.GetLocation(), X = T.GetUnitAxis(EAxis::X), Y = T.GetUnitAxis(EAxis::Y), Z = T.GetUnitAxis(EAxis::Z);
			Line += FString::Printf(TEXT(" wc %.3f %.3f %.3f wx %.4f %.4f %.4f wy %.4f %.4f %.4f wz %.4f %.4f %.4f"), C.X, C.Y, C.Z, X.X, X.Y, X.Z, Y.X, Y.Y, Y.Z, Z.X, Z.Y, Z.Z);
		}
		if (Shield)
		{
			// the shield as drawn (its grip in the fist, swung clear of the knees): the face's middle, forward, up
			const FTransform T = Shield->GetComponentTransform();
			const FVector C = T.GetLocation(), F = T.GetUnitAxis(EAxis::X), U = T.GetUnitAxis(EAxis::Z);
			Line += FString::Printf(TEXT(" dsc %.3f %.3f %.3f dsf %.4f %.4f %.4f dsu %.4f %.4f %.4f"), C.X, C.Y, C.Z, F.X, F.Y, F.Z, U.X, U.Y, U.Z);
		}
		UE_LOG(LogTemp, Display, TEXT("%s"), *Line);
		// (and the elbows and wrists as drawn, and as the pose had them before the physics: each joint's turn off the
		// bind pose, split into its twist about the forearm's line and its bend off it, degrees (HandLog))
		auto Joint = [&](const TArray<FTransform>& X, int32 P, int32 C, float& Twist, float& Bend)
		{
			Twist = Bend = 0.0f;
			if (!X.IsValidIndex(P) || !X.IsValidIndex(C) || !RefCS.IsValidIndex(P) || !RefCS.IsValidIndex(C))
			{
				return;
			}
			const FQuat Ref = RefCS[P].GetRotation().Inverse() * RefCS[C].GetRotation();
			const FQuat Now = X[P].GetRotation().Inverse() * X[C].GetRotation();
			const FQuat Dq = (Ref.Inverse() * Now).GetNormalized();
			// (the forearm's line, elbow to wrist, in the child bone's bind frame)
			const int32 Lo = (Arm[0].B == C || Arm[1].B == C) ? C : P;
			const int32 Hi = Lo == C ? (Arm[0].B == C ? Arm[0].C : Arm[1].C) : C;
			const FVector Axis = RefCS[C].GetRotation().Inverse().RotateVector(RefCS[Hi].GetLocation() - RefCS[Lo].GetLocation()).GetSafeNormal();
			FQuat Sw, Tw;
			Dq.ToSwingTwist(Axis, Sw, Tw);
			Twist = FMath::RadiansToDegrees(FMath::UnwindRadians(Tw.GetTwistAngle(Axis)));
			Bend = FMath::RadiansToDegrees(Sw.GetAngle());
		};
		FString H = FString::Printf(TEXT("HandLog t=%.3f fig %d"), Arena->GetClock(), Index);
		for (int32 s = 0; s < 2; ++s)
		{
			float ET, EB, WT, WB, TET = 0.0f, TEB = 0.0f, TWT = 0.0f, TWB = 0.0f;
			Joint(CS, Arm[s].A, Arm[s].B, ET, EB);
			Joint(CS, Arm[s].B, Arm[s].C, WT, WB);
			if (PhysRig)
			{
				Joint(PhysCS, Arm[s].A, Arm[s].B, TET, TEB);
				Joint(PhysCS, Arm[s].B, Arm[s].C, TWT, TWB);
			}
			// (and what is left of it at the wrist, past the twist bone nearest the hand)
			float Left = WT;
			for (const TPair<int32, float>& Tb : ForeTwist[s])
			{
				Left = FMath::Min(FMath::Abs(Left), FMath::Abs(WT * (1.0f - Tb.Value))) * FMath::Sign(WT);
			}
			H += FString::Printf(TEXT(" s%d et %.1f eb %.1f wt %.1f wb %.1f tet %.1f teb %.1f twt %.1f twb %.1f rw %.1f"), s, ET, EB, WT, WB, TET, TEB, TWT, TWB, Left);
		}
		UE_LOG(LogTemp, Display, TEXT("%s"), *H);
	}
}

void AGhostGladiator::TwistForearms()
{
	// the hand's turn about the forearm's line, off the bind pose, shared out along the forearm: each twist bone turned
	// by as much of it as it lies along the forearm, as the forearm's two bones turn about each other. Left all at the
	// wrist (the twist bones carried with the forearm unturned), it wrung the skin there by up to 180 degrees.
	for (int32 s = 0; s < 2; ++s)
	{
		const int32 Lo = Arm[s].B, Ha = Arm[s].C;
		if (ForeTwist[s].IsEmpty() || !CS.IsValidIndex(Lo) || !CS.IsValidIndex(Ha))
		{
			continue;
		}
		const float Th = WristTwist(CS, s);
		const FVector Axis = (CS[Ha].GetLocation() - CS[Lo].GetLocation()).GetSafeNormal();
		if (Axis.IsNearlyZero())
		{
			continue;
		}
		for (const TPair<int32, float>& Tb : ForeTwist[s])
		{
			// (from where the bind pose has it on the forearm, so it is never turned twice: the target's bones, as the
			// physics men's are drawn from, have had theirs)
			CS[Tb.Key] = RefLocal[Tb.Key] * CS[Lo];
			CS[Tb.Key].SetRotation((FQuat(Axis, FMath::DegreesToRadians(Th * Tb.Value)) * CS[Tb.Key].GetRotation()).GetNormalized());
		}
	}
}

float AGhostGladiator::ElbowTwist(const TArray<FTransform>& X, int32 s) const
{
	// the forearm's turn about its own line on the upper arm, off the bind pose, degrees (-180..180)
	const int32 Ua = Arm[s].A, Lo = Arm[s].B, Ha = Arm[s].C;
	if (!X.IsValidIndex(Ua) || !X.IsValidIndex(Lo) || !RefCS.IsValidIndex(Ha))
	{
		return 0.0f;
	}
	const FQuat Ref = RefCS[Ua].GetRotation().Inverse() * RefCS[Lo].GetRotation();
	const FQuat Now = X[Ua].GetRotation().Inverse() * X[Lo].GetRotation();
	const FQuat Dq = (Ref.Inverse() * Now).GetNormalized();
	const FVector Axis = RefCS[Lo].GetRotation().Inverse().RotateVector(RefCS[Ha].GetLocation() - RefCS[Lo].GetLocation()).GetSafeNormal();
	FQuat Sw, Tw;
	Dq.ToSwingTwist(Axis, Sw, Tw);
	return FMath::RadiansToDegrees(FMath::UnwindRadians(Tw.GetTwistAngle(Axis)));
}

float AGhostGladiator::WristTwist(const TArray<FTransform>& X, int32 s) const
{
	// the hand's turn about the forearm's line off the bind pose, degrees (-180..180)
	const int32 Lo = Arm[s].B, Ha = Arm[s].C;
	if (!X.IsValidIndex(Lo) || !X.IsValidIndex(Ha) || !RefCS.IsValidIndex(Ha))
	{
		return 0.0f;
	}
	const FQuat Ref = RefCS[Lo].GetRotation().Inverse() * RefCS[Ha].GetRotation();
	const FQuat Now = X[Lo].GetRotation().Inverse() * X[Ha].GetRotation();
	const FQuat Dq = (Ref.Inverse() * Now).GetNormalized();
	const FVector Axis = RefCS[Ha].GetRotation().Inverse().RotateVector(RefCS[Ha].GetLocation() - RefCS[Lo].GetLocation()).GetSafeNormal();
	FQuat Sw, Tw;
	Dq.ToSwingTwist(Axis, Sw, Tw);
	return FMath::RadiansToDegrees(FMath::UnwindRadians(Tw.GetTwistAngle(Axis)));
}

void AGhostGladiator::WritePose()
{
	TwistForearms();
	TArray<FTransform>& Local = Body->BoneSpaceTransforms;
	const int32 N = RefCS.Num();
	if (Local.Num() == N)
	{
		// the man's build: a bone's scale across its length, in its own axes (Girth); its children are given the
		// inverse, so every joint stays exactly where the pose above put it
		const bool bBuild = Girth.Num() == N;
		auto Built = [&](int32 i) { FTransform T = CS[i]; if (bBuild) { T.SetScale3D(Girth[i]); } return T; };
		for (int32 i = 0; i < N; ++i)
		{
			Local[i] = Parent[i] == INDEX_NONE ? Built(i) : Built(i).GetRelativeTransform(Built(Parent[i]));
		}
		Body->RefreshBoneTransforms();
	}

	// the kit on its bones; the weapon in the fist along the figure's blade; the shield in the figure's frame
	for (int32 k = 0; k < KitParts.Num(); ++k)
	{
		FTransform OnBone = CS[KitBones[k]];
		if (KitGirth.IsValidIndex(k))
		{
			OnBone.SetScale3D(FVector(KitGirth[k]));
		}
		KitParts[k]->SetWorldTransform(KitOffsets[k] * OnBone * ComponentToWorld);
	}
	for (USceneComponent* H : HeadHair)
	{
		// (The strands are in the body's mesh space as they are. The groom's bounds are not: they come a quarter
		// turn about the vertical off, as the line logged below shows; turning the component to put the bounds
		// right put the hair wrong.)
		H->SetWorldTransform(RefCS[Head].Inverse() * CS[Head] * ComponentToWorld);
	}
	if (!HeadHair.IsEmpty() && !bHairLogged && FitClock > 0.5f)
	{
		bHairLogged = true;
		const FVector HeadAt = ComponentToWorld.TransformPosition(CS[Head].GetLocation());
		for (const USceneComponent* H : HeadHair)
		{
			UE_LOG(LogTemp, Display, TEXT("Colosseum: figure %d hair %s: bounds centre %s radius %.1f, head bone at %s, visible %d"), Index, *H->GetName(),
				*H->Bounds.Origin.ToCompactString(), H->Bounds.SphereRadius, *HeadAt.ToCompactString(), H->IsVisible() ? 1 : 0);
		}
	}
}

void AGhostGladiator::Solve(const AColosseumArena::FSkel& S)
{
	// the body stands at the figure's place, turned to its heading, scaled to the figure's leg
	const FQuat Turn = FrameXY(S.Fw, S.Rt) * FrameXY(MeshFwd, MeshRight).Inverse();
	ComponentToWorld = FTransform(Turn, S.Pos, FVector(1.0f / K));
	Body->SetWorldTransform(ComponentToWorld);
	auto P = [this](const FVector& W) { return ComponentToWorld.InverseTransformPosition(W); };
	auto D = [&Turn](const FVector& W) { return Turn.UnrotateVector(W).GetSafeNormal(); };

	const int32 N = RefCS.Num();
	if (bRefPose)
	{
		CS = RefCS;
	}
	else
	{
		// the trunk's three frames: hips, chest, head (each as a turn from the reference torso)
		const FVector SpineC = D(S.Spine);
		const FVector UpP = (Up + 0.35f * (SpineC - Up)).GetSafeNormal();
		const FQuat DP = FrameZY(UpP, D(S.PelvisRt)) * RefTorso.Inverse();
		const FQuat DC = FrameZY(SpineC, D(S.Rs)) * RefTorso.Inverse();
		const FQuat DH = FrameZY(D(S.HeadUp), D(S.Rs)) * RefTorso.Inverse();

		// arm and leg targets (component space)
		FVector Wrist[2], Ankle[2], FistDir[2], ArmPole[2], LegPole[2], ToeDir[2];
		FQuat HandQ[2];
		for (int32 s = 0; s < 2; ++s)
		{
			const float Side = s == 0 ? -1.0f : 1.0f;
			ArmPole[s] = D(S.ArmSide[s]);           // the figure's own elbow side (continuous, damped)
			// the grip: the weapon's axis runs through the fist from the little finger to the thumb (the left hand: the
			// shield's grip, across to the right), the fingers across it, as near the forearm's line as they can be;
			// biased towards the elbow's pole, so a thrust straight along the forearm keeps the hand's roll defined
			FistDir[s] = D(S.Hand[s] - S.Elbow[s]);
			// the grip axis: the blade (right); the shield's grip, or the trident's shaft for the net fighter (left)
			const bool bTwoHanded = S.Kind == AColosseumArena::EKind::Retiarius && S.Net >= 0.5f;
			const FVector Shaft = (S.Hand[0] - S.Hand[1]).GetSafeNormal();
			FVector Grip = S.Kind == AColosseumArena::EKind::Retiarius ? D(bTwoHanded ? Shaft : S.Blade) : (s == 1 ? D(S.Blade) : D(S.ShieldR));
			const bool bShaft = S.Kind == AColosseumArena::EKind::Retiarius || (S.Kind == AColosseumArena::EKind::Hoplomachus && s == 1);
			if (bShaft)
			{
				// which way the shaft leaves the fist: the wrist straight holds a grip 75 degrees from the forearm
				const float Ang = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(FVector::DotProduct(FistDir[s].GetSafeNormal(), Grip)), -1.0f, 1.0f)));
				const float DevPlus = FMath::Abs(Ang - 75.0f), DevMinus = FMath::Abs(105.0f - Ang);
				if (!bHavePrev)
				{
					ShaftSign[s] = DevPlus <= DevMinus ? 1.0f : -1.0f;
				}
				else if ((ShaftSign[s] > 0.0f ? DevMinus : DevPlus) + 25.0f < (ShaftSign[s] > 0.0f ? DevPlus : DevMinus))
				{
					ShaftSign[s] = -ShaftSign[s];
				}
				Grip *= ShaftSign[s];
			}
			FVector Fingers = Perp(FistDir[s] + ArmPole[s] * 0.35f, Grip);
			if (bHavePrev)
			{
				// with the blade along the forearm any finger direction across it will do: keep the last one there
				const float W = FMath::SmoothStep(0.25f, 0.6f, float(FVector::CrossProduct(FistDir[s], Grip).Size()));
				const FVector Kept = Perp(PrevFingers[s], Grip);
				const FVector Blend = Fingers * W + Kept * (1.0f - W);
				Fingers = Blend.IsNearlyZero() ? Kept : Blend.GetSafeNormal();
			}
			PrevFingers[s] = Fingers;
			HandQ[s] = FRotationMatrix::MakeFromYX(Grip, Fingers).ToQuat() * FRotationMatrix::MakeFromYX(RefThumb[s], RefFinger[s]).ToQuat().Inverse()
				* RefCS[Arm[s].C].GetRotation();
			// the fist on the figure's hand: the wrist where the fist's middle lands on it
			if (bHavePrev && TurnLimit > 0.0f)
			{
				// the fist turns no faster than the limit: a blade swinging through the forearm's line cannot spin it
				const float A = FMath::RadiansToDegrees(PrevHandQ[s].AngularDistance(HandQ[s]));
				if (A > TurnLimit)
				{
					HandQ[s] = FQuat::Slerp(PrevHandQ[s], HandQ[s], TurnLimit / A);
				}
			}
			PrevHandQ[s] = HandQ[s];
			// two hands on the trident: the left fist on its forward grip, 60 cm up the shaft from the right
			const FVector HandAt = (bTwoHanded && s == 0) ? S.Hand[1] + Shaft * 60.0f : S.Hand[s];
			Wrist[s] = P(HandAt) - HandQ[s].RotateVector(FistLocalPos[s]);
			LegPole[s] = D(S.LegSide[s]);
			// the foot: turned to the figure's toe and pitched; the ball (heel up) or the heel (toe up) put exactly on
			// the figure's contact, so a planted foot cannot slide
			ToeDir[s] = D(S.FootDir[s]);
			const FQuat Level = FrameXY(ToeDir[s], FVector::CrossProduct(Up, ToeDir[s])) * FrameXY(RefToe[s], FVector::CrossProduct(Up, RefToe[s])).Inverse();
			const FQuat Pitch(FVector::CrossProduct(Up, ToeDir[s]).GetSafeNormal(), FMath::DegreesToRadians(S.FootPitch[s]));
			FootQ[s] = Pitch * Level;
			FootLevel[s] = Level;
			const FVector BallAt = P(S.Ball[s]) + Up * BallHeight[s];
			if (S.FootPitch[s] >= 0.0f)
			{
				Ankle[s] = BallAt - FootQ[s].RotateVector(RefBallRel[s]);
			}
			else
			{
				const FVector HeelAt = BallAt - Level.RotateVector(RefBallRel[s]) + Level.RotateVector(RefHeelRel[s]);
				Ankle[s] = HeelAt - FootQ[s].RotateVector(RefHeelRel[s]);
			}
			(void)Side;
		}
		FVector Elbow[2], ArmSide[2], Knee[2], LegSide[2];
		FVector Hinge[2][2] = {{FVector::ZeroVector, FVector::ZeroVector}, {FVector::ZeroVector, FVector::ZeroVector}};   // [arm 0 / leg 1][side]: the axis the elbow or knee bends about, normal to the limb's plane

		// the pelvis lowered (never raised) just enough that each foot on the ground is within the leg's reach: a
		// foot pulled off its place would slide
		FVector PelvisAt = P(S.Pelvis) - DP.RotateVector(HipMidOffset);
		{
			float Drop = 0.0f;
			for (int32 s = 0; s < 2; ++s)
			{
				if (!S.Planted[s])
				{
					continue;
				}
				const FVector Hip = PelvisAt + DP.RotateVector(RefCS[Leg[s].A].GetLocation() - RefCS[Pelvis].GetLocation());
				const float Reach = 0.995f * (Leg[s].L1 + Leg[s].L2);
				const FVector V = Hip - Ankle[s];
				const float H2 = float(V.X * V.X + V.Y * V.Y);
				if (V.Size() > Reach && H2 < Reach * Reach)
				{
					Drop = FMath::Max(Drop, float(V.Z) - FMath::Sqrt(Reach * Reach - H2));
				}
			}
			PelvisAt.Z -= Drop;
		}

		for (int32 i = 0; i < N; ++i)
		{
			const int32 Pa = Parent[i];
			FTransform T = Pa == INDEX_NONE ? RefLocal[i] : FistLocal[i] * CS[Pa];    // the fingers closed, the rest as modelled
			const FQuat R0 = RefCS[i].GetRotation();
			switch (Role[i])
			{
			case RPelvis:
				T.SetRotation(DP * R0);
				T.SetLocation(PelvisAt);
				break;
			case RSpine:
			{
				int32 k = 0;
				while (k < 5 && Spine[k] != i) ++k;
				T.SetRotation(FQuat::Slerp(DP, DC, 0.2f * (k + 1)) * R0);
				break;
			}
			case RNeck:
				T.SetRotation(FQuat::Slerp(DC, DH, i == Neck[0] ? 0.33f : 0.66f) * R0);
				break;
			case RHead:
				T.SetRotation(DH * R0);
				break;
			case RClav:
				T.SetRotation(DC * R0);
				break;
			case RUpper:
			case RThigh:
			{
				const bool bArm = Role[i] == RUpper;
				const int32 s = (bArm ? Arm[1].A : Leg[1].A) == i ? 1 : 0;
				const FChain& C = bArm ? Arm[s] : Leg[s];
				FVector Target = bArm ? Wrist[s] : Ankle[s];
				FVector Side;
				FVector Mid = Limb(T.GetLocation(), Target, C.L1, C.L2, bArm ? ArmPole[s] : LegPole[s], Side, bHavePrev ? &PrevSide[bArm ? 0 : 1][s] : nullptr);
				if (bHavePrev && TurnLimit > 0.0f)
				{
					// the bend plane turns about the limb's axis no faster than the limit
					const FVector Axis = (Target - T.GetLocation()).GetSafeNormal();
					const FVector Was = Perp(PrevSide[bArm ? 0 : 1][s], Axis);
					const float A = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(FVector::DotProduct(Was, Side)), -1.0f, 1.0f)));
					if (A > TurnLimit && !Was.IsNearlyZero())
					{
						const FVector NewSide = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(Was, Side), TurnLimit / A).RotateVector(Was);
						Mid += (NewSide - Side) * float(FVector::DotProduct(Mid - T.GetLocation(), Side));
						Side = NewSide;
					}
				}
				if (!bArm)
				{
					// the knee (and its greave) never below the sand, whatever the turn limit and this body's own leg
					// lengths make of the figure's knee: turned up about the hip-ankle line as far as it needs
					// (AColosseumArena::Joints does the same for the figure)
					const bool bQuilt = S.Kind == AColosseumArena::EKind::Thraex || S.Kind == AColosseumArena::EKind::Hoplomachus;
					const float MinZ = ((bQuilt ? 11.8f : 9.5f) - float(S.Pos.Z)) * K;
					const FVector Root = T.GetLocation();
					const FVector Axis = (Target - Root).GetSafeNormal();
					const FVector Cn = Root + Axis * float(FVector::DotProduct(Mid - Root, Axis));
					const float Out = float((Mid - Cn).Size());
					const FVector Ua = Perp(FVector::UpVector, Axis);
					if (Mid.Z < MinZ && Out > 0.5f && !Ua.IsNearlyZero() && Ua.Z > 1e-3f)
					{
						const FVector Va = FVector::CrossProduct(Axis, Ua);
						const FVector Sd = (Mid - Cn) / Out;
						const float Need = (MinZ - float(Cn.Z)) / (Out * float(Ua.Z));
						const float Lim = Need >= 1.0f ? 0.0f : Need <= -1.0f ? UE_PI : FMath::Acos(Need);
						const float Th = FMath::Clamp(FMath::Atan2(float(FVector::DotProduct(Sd, Va)), float(FVector::DotProduct(Sd, Ua))), -Lim, Lim);
						const FVector NewSd = Ua * FMath::Cos(Th) + Va * FMath::Sin(Th);
						Mid = Cn + NewSd * Out;
						Side = Perp(NewSd, Axis);
					}
				}
				PrevSide[bArm ? 0 : 1][s] = Side;
				(bArm ? Elbow : Knee)[s] = Mid;
				(bArm ? ArmSide : LegSide)[s] = Side;
				(bArm ? Wrist : Ankle)[s] = Target;
				// the reference bend: elbows back, knees forward
				const FVector RefDir = (RefCS[C.B].GetLocation() - RefCS[i].GetLocation()).GetSafeNormal();
				const FVector RefSide = Perp(bArm ? -MeshFwd : MeshFwd, RefDir);
				// the frame from the hinge, not from the bend side: the side is ever more along the lower bone as the
				// limb folds (a knee under a kneeling man), and its perpendicular there flips; the hinge never does
				FVector H = FVector::CrossProduct(Target - T.GetLocation(), Side).GetSafeNormal();
				if (H.IsNearlyZero())
				{
					H = FVector::CrossProduct(Mid - T.GetLocation(), Side).GetSafeNormal();
				}
				Hinge[bArm ? 0 : 1][s] = H;
				const FVector Xu = (Mid - T.GetLocation()).GetSafeNormal();
				T.SetRotation(FrameXY(Xu, FVector::CrossProduct(H, Xu)) * FrameXY(RefDir, RefSide).Inverse() * R0);
				break;
			}
			case RLower:
			case RCalf:
			{
				const bool bArm = Role[i] == RLower;
				const int32 s = (bArm ? Arm[1].B : Leg[1].B) == i ? 1 : 0;
				const FChain& C = bArm ? Arm[s] : Leg[s];
				const FVector Target = bArm ? Wrist[s] : Ankle[s];
				const FVector RefDir = (RefCS[C.C].GetLocation() - RefCS[i].GetLocation()).GetSafeNormal();
				const FVector RefSide = Perp(bArm ? -MeshFwd : MeshFwd, RefDir);
				const FVector Xl = (Target - T.GetLocation()).GetSafeNormal();
				const FVector H = Hinge[bArm ? 0 : 1][s];
				T.SetRotation(FrameXY(Xl, H.IsNearlyZero() ? (bArm ? ArmSide : LegSide)[s] : FVector::CrossProduct(H, Xl)) * FrameXY(RefDir, RefSide).Inverse() * R0);
				break;
			}
			case RHand:
			{
				// a fist that holds no grip (the net fighter's right, with his net bunched in it or cast, while the trident
				// is in his left; a shield hand whose board is laid down) is not turned to a grip: it is carried by the forearm as the
				// bind pose has it, turned thumb up (NeutralTwist about the forearm's line), the wrist straight. Turned
				// to the trident it held nothing of, the net fighter's right hand stood 120 to 180 degrees off that,
				// wrung at the wrist (film 67-72). It turns between the two over 0.3 s.
				const int32 s = Arm[1].C == i ? 1 : 0;
				const bool bEmpty = EmptyFist(S, s);
				const float Want = bEmpty ? 1.0f : 0.0f;
				EmptyW[s] = bHavePrev && LastDelta > 0.0f ? FMath::FInterpConstantTo(EmptyW[s], Want, LastDelta, 1.0f / 0.3f) : Want;
				FQuat Q = HandQ[s];
				const int32 Lo = Arm[s].B;
				if (EmptyW[s] > 0.0f && CS.IsValidIndex(Lo))
				{
					const FQuat Bind = RefCS[Lo].GetRotation().Inverse() * RefCS[i].GetRotation();
					const FVector Axis = RefCS[i].GetRotation().Inverse().RotateVector(RefCS[i].GetLocation() - RefCS[Lo].GetLocation()).GetSafeNormal();
					const FQuat Natural = CS[Lo].GetRotation() * Bind * FQuat(Axis, FMath::DegreesToRadians(NeutralTwist));
					Q = FQuat::Slerp(Q, Natural, FMath::SmoothStep(0.0f, 1.0f, EmptyW[s])).GetNormalized();
				}
				T.SetRotation(Q);
				break;
			}
			case RFoot:
			{
				const int32 s = Leg[1].C == i ? 1 : 0;
				T.SetRotation(FootQ[s] * R0);
				break;
			}
			case RBall:
			{
				// heel up: the toes stay flat on the ground
				const int32 s = Ball[1] == i ? 1 : 0;
				T.SetRotation((S.FootPitch[s] > 0.0f ? FootLevel[s] : FootQ[s]) * R0);
				break;
			}
			default:
				break;
			}
			CS[i] = T;
		}
		bHavePrev = true;
		if (FitClock > 1.0f)
		{
			FitClock = 0.0f;
			float WorstFist = 0.0f, WorstBall = 0.0f;
			for (int32 s = 0; s < 2; ++s)
			{
				const FVector Fist = ComponentToWorld.TransformPosition(CS[Arm[s].C].TransformPosition(FistLocalPos[s]));
				WorstFist = FMath::Max(WorstFist, float(FVector::Dist(Fist, S.Hand[s])));
				if (Ball[s] != INDEX_NONE && S.FootPitch[s] >= 0.0f)
				{
					// the ball of the foot against the figure's contact (BallHeight above it)
					const FVector BallW = ComponentToWorld.TransformPosition(CS[Ball[s]].GetLocation());
					WorstBall = FMath::Max(WorstBall, float(FVector::Dist2D(BallW, S.Ball[s])));
				}
			}
			LastFit = FString::Printf(TEXT("figure %d: worst fist error %.1f cm, ball %.1f cm"), Index, WorstFist, WorstBall);
		}
	}

	WritePose();
	auto FistAt = [&](int32 s) { return ComponentToWorld.TransformPosition(CS[Arm[s].C].TransformPosition(FistLocalPos[s])); };
	auto GripOf = [&](int32 s) { return Turn.RotateVector((CS[Arm[s].C].GetRotation() * RefCS[Arm[s].C].GetRotation().Inverse()).RotateVector(RefThumb[s])).GetSafeNormal(); };
	const bool bRet = KitKind == AColosseumArena::EKind::Retiarius;
	// a weapon's point and butt above the sand as drawn too (the fist's turn limit, or its regrip on a shaft, can
	// swing the drawn weapon a moment behind the figure's): pitched no further than the fist's height allows
	auto Clear = [&](const FVector& Dir, const FVector& At, float Front, float Back, float RF, float RB) -> FVector
	{
		const float Lo = -(float(At.Z) - RF - 0.5f) / Front, Hi = (float(At.Z) - RB - 0.5f) / Back;
		const FVector Flat(Dir.X, Dir.Y, 0.0);
		if (Lo > Hi || (Dir.Z >= Lo && Dir.Z <= Hi) || Flat.IsNearlyZero())
		{
			return Dir;
		}
		const float Zc = FMath::Clamp(float(Dir.Z), Lo, Hi);
		return Flat.GetSafeNormal() * FMath::Sqrt(FMath::Max(1.0f - Zc * Zc, 0.0f)) + Up * Zc;
	};
	// a direction turned towards Ref, as little as keeps it within MaxDeg of it
	auto WithinOf = [](const FVector& V, const FVector& Ref, float MaxDeg) -> FVector
	{
		const FVector A = V.GetSafeNormal(), B = Ref.GetSafeNormal();
		if (B.IsNearlyZero() || A.IsNearlyZero())
		{
			return A;
		}
		const float Ang = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(float(A | B), -1.0f, 1.0f)));
		if (Ang <= MaxDeg)
		{
			return A;
		}
		const FQuat Q = FQuat::FindBetweenNormals(A, B);
		return FQuat::Slerp(FQuat::Identity, Q, 1.0f - MaxDeg / Ang).RotateVector(A).GetSafeNormal();
	};
	if (Weapon && bRet && !bRefPose)
	{
		// the trident: with the net, in the left hand at its forward grip, prongs down; after the cast, in both
		const bool bTwo = S.Net >= 0.5f;
		// (in one hand: along the fist's grip, but never more than 25 degrees off the figure's own trident. The shaft
		// runs through the fist either way; when the grip's sign changed the fist turned over at its limited rate and
		// the drawn trident swung end over end with it, half a second at a time)
		const FVector Axis = bTwo ? (FistAt(0) - FistAt(1)).GetSafeNormal() : Clear(WithinOf(GripOf(0) * ShaftSign[0], S.Blade, 25.0f), FistAt(0), 111.0f, 72.0f, 4.0f, 1.6f);
		const FVector Origin = bTwo ? FistAt(1) : FistAt(0) - Axis * 60.0f;
		const FVector Side = FVector::CrossProduct(Up, Axis).IsNearlyZero() ? S.Rt : FVector::CrossProduct(Up, Axis).GetSafeNormal();
		Weapon->SetWorldTransform(FTransform(FrameXY(Axis, Side), Origin));
	}
	if (NetHeld)
	{
		NetHeld->SetVisibility(S.bHasNet && !bRefPose);
		NetHeld->SetWorldTransform(FTransform(FRotationMatrix::MakeFromXZ(S.Fw, Up).ToQuat(), FistAt(1)));
	}
	if (NetThrown)
	{
		// thrown: across in 0.45 s, opening from 0.3 to full; then hanging over him, or spread flat on the sand
		NetThrown->SetVisibility(!S.bHasNet && !bRefPose);
		const float Fly = FMath::Clamp(S.NetTime / 0.45f, 0.0f, 1.0f);
		const bool bOn = S.NetAt.Z > 50.0;
		const FVector C = FMath::Lerp(S.NetFrom, S.NetAt, FMath::SmoothStep(0.0f, 1.0f, Fly)) + Up * (FMath::Sin(UE_PI * Fly) * 50.0f);
		const FVector Flight = FVector(S.NetAt - S.NetFrom).GetSafeNormal2D();
		const FQuat Q = FRotationMatrix::MakeFromXZ(Flight.IsNearlyZero() ? S.Fw : Flight, Up).ToQuat();
		FVector At = C, Scale(FMath::Lerp(0.3f, 1.0f, Fly));
		if (Fly >= 1.0f)
		{
			At = bOn ? FVector(S.NetAt.X, S.NetAt.Y, 108.0) : FVector(S.NetAt.X, S.NetAt.Y, 3.0);
			Scale = bOn ? FVector(1.0f) : FVector(1.3f, 1.3f, 0.1f);
		}
		NetThrown->SetWorldTransform(FTransform(Q, At, Scale));
	}
	if (Dagger)
	{
		// (no longer made: the hoplomachus's dagger is sheathed at his left hip, Dress)
		Dagger->SetVisibility(false);
	}
	if (Weapon && !bRet)
	{
		// (struck from his hand, the weapon is where its flight has it: its grip at WeaponAt, Blade and BladeEdge its turn)
		const FVector Fist = S.bWeaponLoose ? S.WeaponAt : ComponentToWorld.TransformPosition(CS[Arm[1].C].TransformPosition(FistLocalPos[1]));
		const FVector FingerW = Turn.RotateVector(CS[Arm[1].C].GetRotation().RotateVector(RefCS[Arm[1].C].GetRotation().UnrotateVector(RefFinger[1])));
		// along the fist's grip as posed (the fist's turn may be limited a moment behind the figure's blade)
		const FVector GripW = Turn.RotateVector((CS[Arm[1].C].GetRotation() * RefCS[Arm[1].C].GetRotation().Inverse()).RotateVector(RefThumb[1])).GetSafeNormal();
		// the edges in the plane of the blade and the forearm, the true edge (the sica's inner, concave one: its -Z)
		// to the side the knuckles face, as the arena has it (FSkel::BladeEdge); the spear the right way round
		FVector Edge = Perp(S.BladeEdge, GripW);
		if (Edge.IsNearlyZero())
		{
			Edge = Perp(FingerW, GripW);
		}
		const bool bSpear = KitKind == AColosseumArena::EKind::Hoplomachus;
		// (the spear as the trident above: never more than 25 degrees off the figure's own)
		FVector Along = Clear(bSpear ? WithinOf(GripW * ShaftSign[1], S.Blade, 25.0f) : GripW, Fist, bSpear ? 130.0f : 47.0f, bSpear ? 65.0f : 9.0f, bSpear ? 2.0f : 1.5f, bSpear ? 1.4f : 3.0f);
		if ((bPhys || S.bWeaponLoose) && !bRefPose)
		{
			// (through the physics rig: the blade where its body is, and edge on as it is)
			Along = S.Blade.GetSafeNormal();
			Edge = Perp(S.BladeEdge, Along).IsNearlyZero() ? Edge : Perp(S.BladeEdge, Along);
		}
		// his own board: the drawn blade (its fist's turn limited, a moment behind the figure's) passed through the
		// board he holds, 2 cm and more, the more so once the shown board and fists were eased (Settle). The blade is
		// turned about the fist until no part of it is in the board: out from the fist, where it goes across the
		// board's middle surface inside the outline it is through, and what lies beyond comes back to the fist's side;
		// round the edge, each point need only keep off the board. The deepest point moves, a few times over.
		FQuat BladeFixT = FQuat::Identity;
		float BW, BH, BSag, BTh;
		if (Shield && !bRefPose && !bPhys && !S.bShieldDropped && !S.bWeaponLoose && AColosseumArena::GetBoard(KitKind, BW, BH, BSag, BTh))
		{
			const FVector Bf = S.ShieldF.GetSafeNormal(), Bu = S.ShieldU.GetSafeNormal(), Br = FVector::CrossProduct(Bu, Bf).GetSafeNormal();
			const FVector Bc = FistAt(0) + Bf * 5.0f;
			const float W = BW + 0.9f, H = BH + 0.9f, Half = BTh * 0.5f + 0.2f, R = (bSpear ? 1.4f : 1.5f) + 0.5f;
			const float A0 = bSpear ? -65.0f : 6.0f, A1 = bSpear ? 130.0f : (bCurvedWeapon ? 38.2f : 46.3f);
			// (where a point is across the board's curved middle surface: + in front of it)
			auto Across = [&](const FVector& P, float& Y, float& Z) -> float
			{
				const FVector D = P - Bc;
				Y = float(D | Br);
				Z = float(D | Bu);
				const float Yc = FMath::Clamp(Y, -W, W);
				const float Xm = -BSag * FMath::Square(Yc / W) - BTh * 0.5f + 0.2f;
				const float Slope = 2.0f * BSag * Yc / (W * W);
				return (float(D | Bf) - Xm) / FMath::Sqrt(1.0f + Slope * Slope);
			};
			float Yf, Zf;
			const float FistSx = Across(Fist, Yf, Zf);
			const float Side = FistSx >= 0.0f ? 1.0f : -1.0f;
			FVector Dir = Along;
			for (int32 Iter = 0; Iter < 4; ++Iter)
			{
				const FVector EdgeD = Perp(S.BladeEdge, Dir).IsNearlyZero() ? Perp(FingerW, Dir) : Perp(S.BladeEdge, Dir);
				float Worst = 0.0f;
				FVector WorstP = FVector::ZeroVector, Push = FVector::ZeroVector;
				constexpr int32 NPts = 12;
				for (int32 Way = 0; Way < 2; ++Way)
				{
					const float XEnd = Way == 0 ? A1 : A0;
					if (FMath::Abs(XEnd) < 8.0f)
					{
						continue;
					}
					bool bThrough = false, bRound = false;
					float PrevSx = FistSx, PrevY = Yf, PrevZ = Zf;
					for (int32 k = 1; k <= NPts; ++k)
					{
						const float X = XEnd * float(k) / float(NPts);
						// (the sica: straight 13 cm beyond the guard, then curving 7.8 cm off towards its inner edge)
						const float E = bCurvedWeapon ? (X < 19.0f ? 0.0f : X < 29.5f ? 2.0f * (X - 19.0f) / 10.5f : 2.0f + 5.8f * (X - 29.5f) / 8.7f) : 0.0f;
						const FVector Pt = Fist + Dir * X + EdgeD * E;
						float Y, Z;
						const float Sx = Across(Pt, Y, Z);
						if (!bThrough && !bRound && Sx * Side < 0.0f && PrevSx * Side >= 0.0f)
						{
							const float T = PrevSx / (PrevSx - Sx);
							const float Yx = FMath::Lerp(PrevY, Y, T), Zx = FMath::Lerp(PrevZ, Z, T);
							(FMath::Abs(Yx) <= W && FMath::Abs(Zx) <= H ? bThrough : bRound) = true;
						}
						PrevSx = Sx;
						PrevY = Y;
						PrevZ = Z;
						if (FMath::Abs(X) < 8.0f)
						{
							continue;   // (at the fist the turn cannot help)
						}
						float Need;
						FVector To;
						if (bThrough && Sx * Side < 0.0f)
						{
							Need = Half + R - Sx * Side;
							To = Bf * Side;
						}
						else if (FMath::Abs(Y) <= W && FMath::Abs(Z) <= H)
						{
							Need = Half + R - FMath::Abs(Sx);
							To = Bf * (Sx >= 0.0f ? 1.0f : -1.0f);
						}
						else
						{
							const float Dy = FMath::Max(float(FMath::Abs(Y)) - W, 0.0f), Dz = FMath::Max(float(FMath::Abs(Z)) - H, 0.0f);
							const FVector Off = Bf * Sx + Br * (Y > 0.0f ? Dy : -Dy) + Bu * (Z > 0.0f ? Dz : -Dz);
							const float Dist = float(Off.Size());
							Need = Half + R - Dist;
							To = Dist > 1e-3f ? Off / Dist : Bf * Side;
						}
						if (Need > Worst)
						{
							Worst = Need;
							WorstP = Pt;
							Push = To;
						}
					}
				}
				if (Worst <= 0.0f)
				{
					break;
				}
				const FQuat Turn1 = FQuat::FindBetweenVectors(WorstP - Fist, WorstP + Push * (Worst + 0.05f) - Fist);
				Dir = Turn1.RotateVector(Dir).GetSafeNormal();
			}
			// (at most 30 degrees: the blow must still reach where the fight has it)
			BladeFixT = FQuat::FindBetweenNormals(Along, Dir);
			const float FixAng = BladeFixT.GetAngle();
			if (FixAng > FMath::DegreesToRadians(30.0f))
			{
				BladeFixT = FQuat::Slerp(FQuat::Identity, BladeFixT, FMath::DegreesToRadians(30.0f) / FixAng).GetNormalized();
			}
		}
		{
			// (taken at once where it grows, as a blade stops on a board; eased out where it lets go, a critically damped
			// follow of the turn as a rotation vector, so that the blade does not snap back)
			const FVector Target = BladeFixT.ToRotationVector();
			const float Dt = FMath::Clamp(LastDelta, 0.0f, 0.1f);
			if (Dt <= 0.0f || Target.SizeSquared() >= BladeFixV.SizeSquared())
			{
				BladeFixV = Target;
				BladeFixVel = FVector::ZeroVector;
			}
			else
			{
				const float Omega = 2.0f / 0.08f;
				const float Ex = FMath::Exp(-Omega * Dt);
				const FVector Dv = BladeFixV - Target;
				const FVector Tmp = (BladeFixVel + Dv * Omega) * Dt;
				BladeFixVel = (BladeFixVel - Tmp * Omega) * Ex;
				BladeFixV = Target + (Dv + Tmp) * Ex;
			}
			if (!BladeFixV.IsNearlyZero(1e-5f))
			{
				Along = FQuat::MakeFromRotationVector(BladeFixV).RotateVector(Along).GetSafeNormal();
				Edge = Perp(S.BladeEdge, Along).IsNearlyZero() ? Perp(FingerW, Along) : Perp(S.BladeEdge, Along);
			}
		}
		const FQuat Q = bCurvedWeapon ? FRotationMatrix::MakeFromXZ(Along, -Edge).ToQuat() : FrameXY(Along, Edge);
		Weapon->SetWorldTransform(FTransform(bRefPose ? FQuat(Up, 0.0) * FrameXY(S.Fw, S.Rt) : Q, bRefPose ? S.Pos + S.Rt * 70.0 + Up * 100.0 : Fist));
	}
	if (Shield)
	{
		FQuat Q = FRotationMatrix::MakeFromXZ(S.ShieldF, S.ShieldU).ToQuat();
		FVector At = bRefPose ? S.Pos - S.Rt * 80.0 + Up * 100.0 + S.Fw * 20.0 : S.ShieldC;
		if (!bRefPose && !S.bShieldDropped)
		{
			// held: in the arena's frame (its tilt, the lower edge swung off his knees by the contact solve), the grip bar
			// 5 cm behind the face's middle in the drawn left fist
			At = FistAt(0) + S.ShieldF.GetSafeNormal() * 5.0f;
			// never into his own head or helmet as drawn: the drawn head can sit a little off the arena's, which keeps
			// the board clear of its own (Settle). The board moves straight off it by what is in, a continuous push
			// of a centimetre or so at most, and the fist's grip gives that much.
			float HW, HH, HSag, HTh;
			if (!bPhys && CS.IsValidIndex(Head) && AColosseumArena::GetBoard(KitKind, HW, HH, HSag, HTh))
			{
				const FVector Hd = ComponentToWorld.TransformPosition(CS[Head].GetLocation());
				const FVector Hu = S.HeadUp.GetSafeNormal(), Fs = S.Fs.GetSafeNormal();
				const bool bCrest = KitKind == AColosseumArena::EKind::Murmillo || KitKind == AColosseumArena::EKind::Thraex || KitKind == AColosseumArena::EKind::Hoplomachus;
				const float Hr = (KitKind == AColosseumArena::EKind::Murmillo ? 14.5f : bCrest ? 13.5f : 12.5f) + 0.4f;
				const float Cz = KitKind == AColosseumArena::EKind::Thraex ? 26.0f : 28.0f;
				struct FBall { FVector C; float R; };
				const FBall HeadBalls[6] = {
					{Hd + Hu * 2.0f + Fs * 2.0f, Hr}, {Hd + Hu * 5.5f + Fs * 1.5f, Hr}, {Hd + Hu * 9.0f + Fs, Hr},
					{Hd + Hu * 21.0f - Fs * 8.0f, bCrest ? 3.9f : 0.0f}, {Hd + Hu * (0.5f * (21.0f + Cz)) - Fs, bCrest ? 3.9f : 0.0f}, {Hd + Hu * Cz + Fs * 6.0f, bCrest ? 3.9f : 0.0f}};
				const FVector Bf = S.ShieldF.GetSafeNormal(), Bu = S.ShieldU.GetSafeNormal(), Br = FVector::CrossProduct(Bu, Bf).GetSafeNormal();
				const float W = HW + 0.9f, H = HH + 0.9f, Half = HTh * 0.5f + 0.2f;
				for (int32 Iter = 0; Iter < 2; ++Iter)
				{
					float Worst = 0.0f;
					FVector Out = FVector::ZeroVector;
					for (const FBall& Hb : HeadBalls)
					{
						if (Hb.R <= 0.0f)
						{
							continue;
						}
						const FVector Dh = Hb.C - At;
						const float Y = float(Dh | Br), Z = float(Dh | Bu);
						const float Yc = FMath::Clamp(Y, -W, W), Zc = FMath::Clamp(Z, -H, H);
						const float Xm = -HSag * FMath::Square(Yc / W) - HTh * 0.5f + 0.2f;
						const float Sx = float(Dh | Bf) - Xm;
						const FVector Off = Bf * Sx + Br * (Y - Yc) + Bu * (Z - Zc);
						const float Dist = float(Off.Size());
						const float Need = Half + Hb.R - Dist;
						if (Need > Worst && Dist > 1e-3f)
						{
							Worst = Need;
							Out = -Off / Dist;
						}
					}
					if (Worst <= 0.0f)
					{
						break;
					}
					At += Out * (Worst + 0.05f);
				}
			}
		}
		Shield->SetWorldTransform(FTransform(Q, At));
	}
}
