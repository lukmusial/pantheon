#include "ColosseumGrooms.h"

#include "GroomAsset.h"
#include "HairStrandsDatas.h"
#include "Misc/FileHelper.h"
#include "Serialization/MemoryWriter.h"

bool UColosseumGroomExport::ExportGroomStrands(UGroomAsset* Groom, const FString& File)
{
#if WITH_EDITORONLY_DATA
	if (!Groom)
	{
		return false;
	}
	const FHairDescriptionGroups& Groups = Groom->GetHairDescriptionGroups();
	if (Groups.HairGroups.IsEmpty())     // (FHairDescriptionGroups::IsValid is not exported)
	{
		UE_LOG(LogTemp, Warning, TEXT("Colosseum: %s has no strand data"), *Groom->GetName());
		return false;
	}
	TArray<uint8> Bytes;
	FMemoryWriter W(Bytes);
	W.Serialize(const_cast<char*>("CGS1"), 4);
	int32 NumGroups = Groups.HairGroups.Num();
	W << NumGroups;
	for (const FHairDescriptionGroup& G : Groups.HairGroups)
	{
		const FHairStrandsRawDatas& S = G.Strands;
		int32 Curves = S.StrandsCurves.CurvesCount.Num();
		int32 Points = S.StrandsPoints.PointsPosition.Num();
		W << Curves << Points;
		for (int32 c = 0; c < Curves; ++c)
		{
			int32 N = S.StrandsCurves.CurvesCount[c];
			W << N;
		}
		const bool bRadius = S.StrandsPoints.PointsRadius.Num() == Points;
		for (int32 p = 0; p < Points; ++p)
		{
			FVector3f P = S.StrandsPoints.PointsPosition[p];
			float R = bRadius ? S.StrandsPoints.PointsRadius[p] : 0.0f;
			W << P.X << P.Y << P.Z << R;
		}
	}
	return FFileHelper::SaveArrayToFile(Bytes, *File);
#else
	return false;
#endif
}
