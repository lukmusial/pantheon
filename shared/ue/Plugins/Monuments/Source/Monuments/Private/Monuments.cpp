#include "Monuments.h"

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
}
