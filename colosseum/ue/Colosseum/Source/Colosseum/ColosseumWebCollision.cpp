#include "ColosseumWebCollision.h"

#include "Components/StaticMeshComponent.h"
#include "Engine/Level.h"
#include "Engine/LevelStreaming.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "PhysicsEngine/BodySetup.h"
#if PLATFORM_WASM
#include <emscripten/emscripten.h>
#endif

namespace
{
	// The Shipping web build writes no log; its console shows these lines
	void Say(const FString& S)
	{
		UE_LOG(LogTemp, Warning, TEXT("[colosseum] web collision: %s"), *S);
#if PLATFORM_WASM
		emscripten_log(EM_LOG_CONSOLE, "[colosseum] web collision: %s", TCHAR_TO_UTF8(*S));
#endif
	}

	struct FReader
	{
		const TArray<uint8>& D;
		int64 P = 0;
		bool bBad = false;
		bool Need(int64 N) { bBad |= P + N > D.Num(); return !bBad; }
		uint32 U32() { uint32 V = 0; if (Need(4)) { FMemory::Memcpy(&V, D.GetData() + P, 4); P += 4; } return V; }
		uint16 U16() { uint16 V = 0; if (Need(2)) { FMemory::Memcpy(&V, D.GetData() + P, 2); P += 2; } return V; }
		float F32() { float V = 0; if (Need(4)) { FMemory::Memcpy(&V, D.GetData() + P, 4); P += 4; } return V; }
		FString Str() { const int32 N = U16(); FString S; if (Need(N)) { S = FString(FUTF8ToTCHAR((const ANSICHAR*)D.GetData() + P, N)); P += N; } return S; }
	};
}

bool UColosseumWebCollisionMesh::GetPhysicsTriMeshData(FTriMeshCollisionData* CollisionData, bool InUseAllTriData)
{
	CollisionData->Vertices = Vertices;
	CollisionData->Indices = Indices;
	CollisionData->MaterialIndices.Init(0, Indices.Num());
	CollisionData->bFlipNormals = true;   // as UStaticMesh::GetPhysicsTriMeshData
	CollisionData->bDeformableMesh = false;
	CollisionData->bFastCook = false;
	return Indices.Num() > 0;
}

AColosseumWebCollision::AColosseumWebCollision()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = true;
}

AColosseumWebCollision* AColosseumWebCollision::Start(UWorld* World, const TArray<ULevelStreaming*>& InLevels)
{
	if (!World)
	{
		return nullptr;
	}
	AColosseumWebCollision* B = World->SpawnActor<AColosseumWebCollision>();
	if (!B)
	{
		return nullptr;
	}
	for (ULevelStreaming* L : InLevels)
	{
		B->Levels.Add(L);
	}
	if (!B->Load())
	{
		B->bDone = true;
	}
	return B;
}

bool AColosseumWebCollision::IsDone(const UWorld* World)
{
	for (TActorIterator<AColosseumWebCollision> It(const_cast<UWorld*>(World)); It; ++It)
	{
		if (!It->bDone)
		{
			return false;
		}
	}
	return true;
}

bool AColosseumWebCollision::Load()
{
	FString File = FPaths::ProjectContentDir() / TEXT("WebData") / TEXT("coll.bin");
#if !UE_BUILD_SHIPPING
	FParse::Value(FCommandLine::Get(), TEXT("ColosseumWebColl="), File);   // tests: another coll.bin
#endif
	if (!FFileHelper::LoadFileToArray(Data, *File, FILEREAD_Silent))
	{
		return false;
	}
	FReader R{Data};
	const uint32 Magic = R.U32();
	if (Magic != 0x31435743 && Magic != 0x32435743)   // "CWC1", "CWC2"
	{
		Say(TEXT("coll.bin has no CWC1 or CWC2 header, ignored"));
		return false;
	}
	bParallelogram = Magic == 0x32435743;
	const uint32 N = R.U32();
	Grid = R.F32();
	for (uint32 I = 0; I < N && !R.bBad; ++I)
	{
		const int64 At = R.P;
		const FString Path = R.Str();
		R.U32();
		R.U32();
		const int64 LX = R.U32(), LY = R.U32(), LZ = R.U32(), LC = R.U32();
		R.P += LX + LY + LZ + LC;
		Offsets.Add(Path, int32(At));
	}
	if (R.bBad)
	{
		Say(TEXT("coll.bin is truncated, ignored"));
		Offsets.Empty();
		return false;
	}
	Say(FString::Printf(TEXT("%d meshes in coll.bin (%d bytes)"), Offsets.Num(), Data.Num()));
	return true;
}

UColosseumWebCollisionMesh* AColosseumWebCollision::MeshFor(const FString& Path, const UStaticMeshComponent* From)
{
	if (TObjectPtr<UColosseumWebCollisionMesh>* Found = Meshes.Find(Path))
	{
		return *Found;
	}
	const int32* At = Offsets.Find(Path);
	if (!At)
	{
		return nullptr;
	}
	const double T = FPlatformTime::Seconds();
	if (StartTime == 0.0)
	{
		StartTime = T;   // the first level is loaded: cooking starts
	}
	FReader R{Data, *At};
	R.Str();
	const uint32 NV = R.U32(), NT = R.U32();
	int64 Len[4];
	for (int64& L : Len) L = R.U32();
	if (!R.Need(Len[0] + Len[1] + Len[2] + Len[3]))
	{
		return nullptr;
	}
	// positions: per axis, zigzag LEB128 changes of the vertex (in first-use order) on a Grid-cm lattice: from the vertex
	// before it (CWC1), or (CWC2) from the parallelogram prediction where the vertex's triangle has its other two corners
	// already and shares their edge with an earlier triangle (the two corners less that triangle's third), else from the
	// vertex before it (web_arch.py coll_record)
	auto Varint = [](const uint8*& C, const uint8* End, uint32& Out)
	{
		uint32 V = 0, Shift = 0;
		while (C < End && (*C & 0x80) && Shift < 28) { V |= uint32(*C++ & 0x7F) << Shift; Shift += 7; }
		if (C >= End) return false;
		Out = V | (uint32(*C++) << Shift);
		return true;
	};
	UColosseumWebCollisionMesh* M = NewObject<UColosseumWebCollisionMesh>(this);
	M->Vertices.SetNumUninitialized(NV);
	M->Indices.SetNumUninitialized(NT);
	const uint8* Axis[3];
	const uint8* AxisEnd[3];
	const uint8* Stream = Data.GetData() + R.P;
	for (int32 K = 0; K < 3; ++K)
	{
		Axis[K] = Stream;
		AxisEnd[K] = Stream + Len[K];
		Stream += Len[K];
	}
	// index codes: 0 = the next new vertex, n = the vertex n before it
	const uint8* C = Stream;
	const uint8* End = C + Len[3];
	TArray<FIntVector> Q;
	Q.SetNumUninitialized(NV);
	TMap<uint64, int32> Opposite;   // CWC2: directed edge (a, b) of a decoded triangle -> its third corner
	if (bParallelogram)
	{
		Opposite.Reserve(int32(NT) * 3);
	}
	auto EdgeKey = [](int32 A, int32 B) { return (uint64(uint32(A)) << 32) | uint32(B); };
	FIntVector Prev(0, 0, 0);
	int32 Next = 0;
	bool bBad = false;
	for (uint32 Tri = 0; Tri < NT && !bBad; ++Tri)
	{
		int32 Corner[3];
		bool bNew[3];
		for (int32 c = 0; c < 3 && !bBad; ++c)
		{
			uint32 Code = 0;
			if (!Varint(C, End, Code)) { bBad = true; break; }
			bNew[c] = Code == 0;
			Corner[c] = Code == 0 ? Next++ : Next - int32(Code);
			bBad |= Corner[c] < 0 || Corner[c] >= int32(NV);
		}
		if (bBad)
		{
			break;
		}
		// the new corners in order, each predicted from what is known before it (the corners after it are known
		// once their own codes say they are old: Known is the count of vertices with positions)
		for (int32 c = 0; c < 3 && !bBad; ++c)
		{
			if (!bNew[c])
			{
				continue;
			}
			const int32 V = Corner[c];
			FIntVector Pred = Prev;
			if (bParallelogram)
			{
				const int32 A = Corner[(c + 1) % 3], B = Corner[(c + 2) % 3];
				if (A < V && B < V)
				{
					if (const int32* O = Opposite.Find(EdgeKey(B, A)))
					{
						Pred = Q[A] + Q[B] - Q[*O];
					}
				}
			}
			for (int32 K = 0; K < 3; ++K)
			{
				uint32 Z = 0;
				if (!Varint(Axis[K], AxisEnd[K], Z)) { bBad = true; break; }
				Pred[K] += int32(Z >> 1) ^ -int32(Z & 1);
			}
			Q[V] = Pred;
			Prev = Pred;
		}
		if (!bBad)
		{
			if (bParallelogram)
			{
				for (int32 c = 0; c < 3; ++c)
				{
					Opposite.Add(EdgeKey(Corner[c], Corner[(c + 1) % 3]), Corner[(c + 2) % 3]);
				}
			}
			FTriIndices& Face = M->Indices[Tri];
			Face.v0 = Corner[0];
			Face.v1 = Corner[1];
			Face.v2 = Corner[2];
		}
	}
	bBad |= Next != int32(NV);
	if (!bBad)
	{
		for (uint32 V = 0; V < NV; ++V)
		{
			M->Vertices[V] = FVector3f(float(Q[V].X) * Grid, float(Q[V].Y) * Grid, float(Q[V].Z) * Grid);
			M->Box += M->Vertices[V];
		}
	}
	if (bBad)
	{
		Say(FString::Printf(TEXT("bad mesh data for %s"), *Path));
		return nullptr;
	}
	UBodySetup* BS = NewObject<UBodySetup>(M);
	const UBodySetup* Src = From->GetStaticMesh() ? From->GetStaticMesh()->GetBodySetup() : nullptr;
	BS->bDoubleSidedGeometry = Src ? Src->bDoubleSidedGeometry : true;
	BS->PhysMaterial = Src ? Src->PhysMaterial : nullptr;
	BS->CollisionTraceFlag = CTF_UseComplexAsSimple;
	BS->bGenerateMirroredCollision = false;
	M->BodySetup = BS;
	Meshes.Add(Path, M);
	Triangles += NT;
	DecodeSeconds += FPlatformTime::Seconds() - T;
	++Pending;
	TWeakObjectPtr<UColosseumWebCollisionMesh> Weak(M);
	BS->CreatePhysicsMeshesAsync(FOnAsyncPhysicsCookFinished::CreateWeakLambda(this, [this, Weak](bool bOk)
	{
		if (UColosseumWebCollisionMesh* Done = Weak.Get())
		{
			Done->bCooked = bOk;
			Done->Vertices.Empty();   // the cook copied them; the trimesh is all that stays
			Done->Indices.Empty();
		}
		--Pending;
	}));
	return M;
}

void AColosseumWebCollision::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (bDone)
	{
		SetActorTickEnabled(false);
		return;
	}
	bool bAllLoaded = true;
	for (const TWeakObjectPtr<ULevelStreaming>& WL : Levels)
	{
		ULevelStreaming* L = WL.Get();
		ULevel* Level = L ? L->GetLoadedLevel() : nullptr;
		if (!Level)
		{
			bAllLoaded &= L == nullptr;
			continue;
		}
		if (Handled.Contains(Level))
		{
			continue;
		}
		Handled.Add(Level);
		for (AActor* A : Level->Actors)
		{
			if (!A)
			{
				continue;
			}
			TInlineComponentArray<UStaticMeshComponent*> Comps(A);
			for (UStaticMeshComponent* SM : Comps)
			{
				if (!SM->GetStaticMesh() || SM->GetCollisionEnabled() == ECollisionEnabled::NoCollision)
				{
					continue;
				}
				if (UColosseumWebCollisionMesh* M = MeshFor(SM->GetStaticMesh()->GetPathName(), SM))
				{
					Waiting.Emplace(SM, M);
				}
			}
		}
	}
	if (bAllLoaded && Pending == 0)
	{
		Finish();
	}
}

void AColosseumWebCollision::Finish()
{
	const double CookEnd = FPlatformTime::Seconds();
	// each mesh's own body setup becomes the cooked one, so every component of it (an instanced one per instance, as
	// in the cooked build) builds its bodies from these triangles with its own collision settings; components already
	// in the world rebuild their physics state now, any registered later (a level shown later) build it themselves
	int32 Added = 0, Failed = 0, Swapped = 0;
	for (const auto& W : Waiting)
	{
		UStaticMeshComponent* SM = W.Key.Get();
		UColosseumWebCollisionMesh* M = W.Value.Get();
		UStaticMesh* Mesh = SM ? SM->GetStaticMesh() : nullptr;
		if (!Mesh || !M || !M->bCooked)
		{
			++Failed;
			continue;
		}
		if (Mesh->GetBodySetup() != M->BodySetup)
		{
			Mesh->SetBodySetup(M->BodySetup);
			++Swapped;
		}
		if (SM->IsRegistered())
		{
			SM->RecreatePhysicsState();
		}
		++Added;
	}
	Say(FString::Printf(TEXT("%d meshes, %lld triangles: decode %.2f s, decode+cook %.2f s; %d meshes swapped, %d components (%d failed)"),
		Meshes.Num(), Triangles, DecodeSeconds, CookEnd - StartTime, Swapped, Added, Failed));
	Waiting.Empty();
	Data.Empty();
	Offsets.Empty();
	bDone = true;
}
