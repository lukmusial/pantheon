#include "MonumentsLeakTest.h"

#include "CollisionQueryParams.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "Misc/FileHelper.h"
#include "Monuments.h"

namespace Monuments
{
	int32 RunLeakTest(UWorld* World, float CapsuleRadius, float CapsuleHalfHeight, const TArray<FLeakSeed>& Seeds,
		const FLeakOptions& Options, const FString& OutFile, const FString& Title)
	{
		TArray<FString> Lines;
		auto Say = [&Lines](const FString& S)
		{
			UE_LOG(LogMonuments, Display, TEXT("[leak] %s"), *S);
			Lines.Add(S);
		};
		if (!Title.IsEmpty())
		{
			Say(Title);
		}
		const FCollisionShape Shape = FCollisionShape::MakeCapsule(CapsuleRadius, CapsuleHalfHeight);
		FCollisionQueryParams Params(TEXT("MonumentsLeakTest"), true);
		if (Options.Ignore)
		{
			Params.AddIgnoredActor(Options.Ignore);
		}
		auto Blocked = [&](const FVector& A, const FVector& B)
		{
			return World->SweepTestByChannel(A, B, FQuat::Identity, ECC_Pawn, Shape, Params);
		};
		auto Fits = [&](const FVector& P)
		{
			return !World->OverlapAnyTestByChannel(P, FQuat::Identity, ECC_Pawn, Shape, Params);
		};
		bool bSelfOk = true;
		for (const auto& T : Options.SelfTests)
		{
			const bool bBlocked = Blocked(FromBlender(T.Get<1>()), FromBlender(T.Get<2>()));
			const bool bOk = bBlocked == T.Get<3>();
			bSelfOk &= bOk;
			Say(FString::Printf(TEXT("self-test %s: %s (%s)"), *T.Get<0>(), bBlocked ? TEXT("blocked") : TEXT("open"), bOk ? TEXT("ok") : TEXT("WRONG")));
		}

		const double T0 = FPlatformTime::Seconds();
		const FIntVector Dirs[6] = {FIntVector(1, 0, 0), FIntVector(-1, 0, 0), FIntVector(0, 1, 0), FIntVector(0, -1, 0),
			FIntVector(0, 0, 1), FIntVector(0, 0, -1)};
		const float Step = Options.Step;
		int32 Leaks = 0, Sealed = 0, Skipped = 0;
		for (const FLeakSeed& Seed : Seeds)
		{
			const FVector Start = FromBlender(Seed.Blender);
			const FString Where = FString::Printf(TEXT("%s at (%.1f, %.1f, %.1f)"), *Seed.Name, Seed.Blender.X, Seed.Blender.Y, Seed.Blender.Z);
			if (!Fits(Start))
			{
				Say(FString::Printf(TEXT("%s: no room for the capsule there, skipped"), *Where));
				++Skipped;
				continue;
			}
			if (Options.EnclosedWithin > 0.0f)
			{
				bool bInside = true;
				for (const FVector& D : {FVector(1, 0, 0), FVector(-1, 0, 0), FVector(0, 1, 0), FVector(0, -1, 0), FVector(0, 0, 1)})
				{
					FHitResult Hit;
					bInside &= World->LineTraceSingleByChannel(Hit, Start, Start + D * Options.EnclosedWithin, ECC_Pawn, Params);
				}
				if (!bInside)
				{
					++Skipped;
					continue;    // not in a solid here (quietly: in the ruin most seeds of the whole building are)
				}
			}
			if (const TCHAR* Open = Options.OpenSpace ? Options.OpenSpace(Seed.Blender) : nullptr)
			{
				Say(FString::Printf(TEXT("%s: the seed itself is in %s, skipped"), *Where, Open));
				++Skipped;
				continue;
			}
			TMap<FIntVector, FIntVector> Parent;
			Parent.Reserve(1 << 16);
			Parent.Add(FIntVector::ZeroValue, FIntVector::ZeroValue);
			TArray<FIntVector> Queue;
			Queue.Add(FIntVector::ZeroValue);
			int32 Head = 0;
			const TCHAR* Escape = nullptr;
			FIntVector EscapeCell;
			auto At = [&Start, Step](const FIntVector& K) { return Start + FVector(K) * Step; };
			while (Head < Queue.Num() && Parent.Num() < Options.CellLimit && !Escape)
			{
				const FIntVector K = Queue[Head++];
				const FVector P = At(K);
				for (const FIntVector& D : Dirs)
				{
					const FIntVector N = K + D;
					if (Parent.Contains(N))
					{
						continue;
					}
					const FVector PN = At(N);
					if (PN.Z < Options.MinZ || PN.Z > Options.MaxZ || Blocked(P, PN))
					{
						continue;
					}
					Parent.Add(N, K);
					Queue.Add(N);
					if (const TCHAR* Open = Options.OpenSpace ? Options.OpenSpace(ToBlender(PN)) : nullptr)
					{
						Escape = Open;
						EscapeCell = N;
						break;
					}
				}
			}
			if (!Escape)
			{
				++Sealed;
				Say(FString::Printf(TEXT("%s: sealed (%d cells%s)"), *Where, Parent.Num(), Parent.Num() >= Options.CellLimit ? TEXT(", LIMIT") : TEXT("")));
				continue;
			}
			++Leaks;
			// the way out, from the seed: the last cells inside the masonry are where the hole is
			TArray<FIntVector> Path;
			for (FIntVector K = EscapeCell; ; K = Parent[K])
			{
				Path.Insert(K, 0);
				if (K == FIntVector::ZeroValue)
				{
					break;
				}
			}
			FString Trail;
			const int32 From = FMath::Max(0, Path.Num() - 24);
			for (int32 i = From; i < Path.Num(); i += 2)
			{
				const FVector B = ToBlender(At(Path[i]));
				Trail += FString::Printf(TEXT(" (%.2f, %.2f, %.2f)"), B.X, B.Y, B.Z);
			}
			Say(FString::Printf(TEXT("%s: LEAK into %s after %d cells, path length %d; its last steps:%s"),
				*Where, Escape, Parent.Num(), Path.Num(), *Trail));
		}
		Say(FString::Printf(TEXT("%d of %d seeds leak, %d sealed, %d skipped (%.0f s)%s"), Leaks, Seeds.Num(), Sealed, Skipped,
			FPlatformTime::Seconds() - T0, bSelfOk ? TEXT("") : TEXT("; A SELF-TEST FAILED")));
		FFileHelper::SaveStringArrayToFile(Lines, *OutFile);
		return bSelfOk ? Leaks : -1;
	}
}
