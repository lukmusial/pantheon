#include "PantheonLeakTest.h"

#include "MonumentsLeakTest.h"

namespace
{
	/** Where the visitor may legitimately be, or nullptr inside the masonry's hollows (Blender metres). */
	const TCHAR* OpenSpace(const FVector& B)
	{
		const double R = FMath::Sqrt(B.X * B.X + B.Y * B.Y);
		const double FromCentre = FMath::Sqrt(R * R + FMath::Square(B.Z - 21.72));
		if ((R < 20.5 && B.Z < 21.0) || (B.Z >= 21.0 && FromCentre < 20.9))
		{
			return TEXT("the rotunda");
		}
		if (B.Y > 34.5)
		{
			return TEXT("the portico");
		}
		const bool bBlock = FMath::Abs(B.X) < 17.6 && B.Y > 13.0 && B.Y < 34.0;
		if (R > 30.2 && !bBlock)
		{
			return TEXT("the open air");
		}
		if (B.Z > 47.0)
		{
			return TEXT("the open air above");
		}
		return nullptr;
	}
}

int32 RunPantheonLeakTest(UWorld* World, float CapsuleRadius, float CapsuleHalfHeight, const FString& OutFile, const AActor* Visitor)
{
	TArray<Monuments::FLeakSeed> Seeds;
	for (int32 k = 0; k < 8; ++k)
	{
		const double Pier = FMath::DegreesToRadians(22.5 + 45.0 * k), Axis = FMath::DegreesToRadians(45.0 * k);
		Seeds.Add({TEXT("drum wall, behind a pier"), FVector(25.0 * FMath::Cos(Pier), 25.0 * FMath::Sin(Pier), 4.0)});
		if (k != 2)   // not the doorway
		{
			Seeds.Add({TEXT("drum wall, behind a recess"), FVector(27.3 * FMath::Cos(Axis), 27.3 * FMath::Sin(Axis), 4.0)});
		}
		Seeds.Add({TEXT("attic wall"), FVector(24.8 * FMath::Cos(Pier), 24.8 * FMath::Sin(Pier), 17.0)});
	}
	for (const double El : {20.0, 50.0})
	{
		const double E = FMath::DegreesToRadians(El), A = FMath::DegreesToRadians(200.0);
		Seeds.Add({TEXT("dome shell"), FVector(22.47 * FMath::Cos(E) * FMath::Cos(A), 22.47 * FMath::Cos(E) * FMath::Sin(A), 21.72 + 22.47 * FMath::Sin(E))});
	}
	Seeds.Add({TEXT("portico block, low"), FVector(10.0, 31.0, 4.0)});
	Seeds.Add({TEXT("portico block, high"), FVector(-8.0, 30.0, 20.0)});
	Seeds.Add({TEXT("portico block, top"), FVector(12.0, 25.0, 23.5)});

	Monuments::FLeakOptions O;
	O.Step = 25.0f;
	O.CellLimit = 6000000;                       // enough for the whole hollow of the drum and attic
	O.MinZ = CapsuleHalfHeight + 2.0f;           // cm: nothing below the ground
	O.MaxZ = 5000.0f;
	O.Ignore = Visitor;
	O.OpenSpace = OpenSpace;
	O.SelfTests.Add(MakeTuple(FString(TEXT("through the rotunda wall")), FVector(0, -15, 1.5), FVector(0, -30, 1.5), true));
	O.SelfTests.Add(MakeTuple(FString(TEXT("across the floor")), FVector(-3, 0, 1.5), FVector(3, 0, 1.5), false));
	return Monuments::RunLeakTest(World, CapsuleRadius, CapsuleHalfHeight, Seeds, O, OutFile);
}
