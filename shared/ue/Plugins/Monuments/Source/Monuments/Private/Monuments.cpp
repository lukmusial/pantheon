#include "Monuments.h"

#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "HAL/FileManager.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"

DEFINE_LOG_CATEGORY(LogMonuments);

IMPLEMENT_MODULE(FMonumentsModule, Monuments)

namespace Monuments
{
	bool Flag(const FString& Prefix, const TCHAR* Name)
	{
		return FParse::Param(FCommandLine::Get(), *(Prefix + Name));
	}

	bool Value(const FString& Prefix, const TCHAR* Name, FString& Out)
	{
		return FParse::Value(FCommandLine::Get(), *(Prefix + Name + TEXT("=")), Out);
	}

	bool Value(const FString& Prefix, const TCHAR* Name, float& Out)
	{
		return FParse::Value(FCommandLine::Get(), *(Prefix + Name + TEXT("=")), Out);
	}

	bool Value(const FString& Prefix, const TCHAR* Name, int32& Out)
	{
		return FParse::Value(FCommandLine::Get(), *(Prefix + Name + TEXT("=")), Out);
	}

	void AppendLine(const FString& File, const FString& Line)
	{
		FFileHelper::SaveStringToFile(Line + TEXT("\n"), *File, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM, &IFileManager::Get(), FILEWRITE_Append);
	}

	bool FastTestWaits()
	{
		static const bool bFast = FParse::Param(FCommandLine::Get(), TEXT("MonumentsFastWaits"));
		return bFast;
	}

	bool FRestCheck::Update(const ACharacter* Character, float DeltaSeconds)
	{
		if ((!FastTestWaits() && !bAlways) || !Character || !Character->GetCharacterMovement())
		{
			return false;
		}
		const UCharacterMovementComponent* Move = Character->GetCharacterMovement();
		const FVector P = Character->GetActorLocation();
		const bool bHeld = Move->IsMovingOnGround() || Move->IsFlying();
		const bool bSlow = Move->Velocity.Size() < 1.0f;
		const bool bStill = bHasLast && FVector::Dist(P, Last) <= 1.0f * FMath::Max(DeltaSeconds, 1e-3f);
		Last = P;
		bHasLast = true;
		Count = (bHeld && bSlow && bStill) ? Count + 1 : 0;
		return Count >= Frames;
	}
}
