#include "GhostGladiator.h"

#include "Components/PoseableMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"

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
		RefThumb[s] = Perp(Knuckles, Finger);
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
		Dagger = MakePart(Kit(TEXT("SM_Pugio")));
		break;
	case EK::Retiarius:
	{
		Wear(TEXT("SM_Galerus"), TEXT("upperarm_l")); Wear(TEXT("SM_ManicaUpperL"), TEXT("upperarm_l")); Wear(TEXT("SM_ManicaLowerL"), TEXT("lowerarm_l"));
		Wear(TEXT("SM_BeltWide"), TEXT("pelvis"));
		// the pugio in the belt at the right hip, point down and a little forward (mesh space: right -X, front +Y)
		const FVector X = FVector(0.0, 0.25, -1.0).GetSafeNormal();
		AddKit(Kit(TEXT("SM_Pugio")), TEXT("pelvis"), FTransform(FRotationMatrix::MakeFromXZ(X, FVector(-1, 0, 0)).ToQuat(), FVector(-17.0, 6.0, 94.0)));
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

void AGhostGladiator::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	AColosseumArena::FSkel S;
	if (!Arena.IsValid() || !Arena->GetSkel(Index, S) || RefCS.IsEmpty())
	{
		return;
	}
	LastSkel = S;
	Solve(S);
	FitClock += DeltaSeconds;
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
			const FVector Grip = S.Kind == AColosseumArena::EKind::Retiarius ? D(bTwoHanded ? Shaft : S.Blade) : (s == 1 ? D(S.Blade) : D(S.ShieldR));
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
				T.SetRotation(HandQ[Arm[1].C == i ? 1 : 0]);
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

	TArray<FTransform>& Local = Body->BoneSpaceTransforms;
	if (Local.Num() == N)
	{
		for (int32 i = 0; i < N; ++i)
		{
			Local[i] = Parent[i] == INDEX_NONE ? CS[i] : CS[i].GetRelativeTransform(CS[Parent[i]]);
		}
		Body->RefreshBoneTransforms();
	}

	// the kit on its bones; the weapon in the fist along the figure's blade; the shield in the figure's frame
	for (int32 k = 0; k < KitParts.Num(); ++k)
	{
		KitParts[k]->SetWorldTransform(KitOffsets[k] * CS[KitBones[k]] * ComponentToWorld);
	}
	auto FistAt = [&](int32 s) { return ComponentToWorld.TransformPosition(CS[Arm[s].C].TransformPosition(FistLocalPos[s])); };
	auto GripOf = [&](int32 s) { return Turn.RotateVector((CS[Arm[s].C].GetRotation() * RefCS[Arm[s].C].GetRotation().Inverse()).RotateVector(RefThumb[s])).GetSafeNormal(); };
	const bool bRet = KitKind == AColosseumArena::EKind::Retiarius;
	if (Weapon && bRet && !bRefPose)
	{
		// the trident: with the net, in the left hand at its forward grip, prongs down; after the cast, in both
		const bool bTwo = S.Net >= 0.5f;
		const FVector Axis = bTwo ? (FistAt(0) - FistAt(1)).GetSafeNormal() : GripOf(0);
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
		// the hoplomachus's dagger in the shield hand, point forward past the shield's edge
		const FVector X = (S.Fs + Up * 0.25f).GetSafeNormal();
		Dagger->SetWorldTransform(FTransform(FRotationMatrix::MakeFromXZ(X, Up).ToQuat(), FistAt(0) + S.Fs * 4.0f));
	}
	if (Weapon && !bRet)
	{
		const FVector Fist = ComponentToWorld.TransformPosition(CS[Arm[1].C].TransformPosition(FistLocalPos[1]));
		const FVector FingerW = Turn.RotateVector(CS[Arm[1].C].GetRotation().RotateVector(RefCS[Arm[1].C].GetRotation().UnrotateVector(RefFinger[1])));
		// along the fist's grip as posed (the fist's turn may be limited a moment behind the figure's blade)
		const FVector GripW = Turn.RotateVector((CS[Arm[1].C].GetRotation() * RefCS[Arm[1].C].GetRotation().Inverse()).RotateVector(RefThumb[1])).GetSafeNormal();
		const FQuat Q = bCurvedWeapon ? FrameXY(GripW, FVector::CrossProduct(Up, GripW).IsNearlyZero() ? S.Rt : FVector::CrossProduct(Up, GripW))
		                              : FrameXY(GripW, Perp(FingerW, GripW));
		Weapon->SetWorldTransform(FTransform(bRefPose ? FQuat(Up, 0.0) * FrameXY(S.Fw, S.Rt) : Q, bRefPose ? S.Pos + S.Rt * 70.0 + Up * 100.0 : Fist));
	}
	if (Shield)
	{
		const FQuat Q = FRotationMatrix::MakeFromXZ(S.ShieldF, S.ShieldU).ToQuat();
		Shield->SetWorldTransform(FTransform(Q, bRefPose ? S.Pos - S.Rt * 80.0 + Up * 100.0 + S.Fw * 20.0 : S.ShieldC));
	}
}
