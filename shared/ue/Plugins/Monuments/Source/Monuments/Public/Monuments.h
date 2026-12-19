// Shared code of the monument walk-throughs (the Pantheon, the Colosseum).
//
// Both projects write places in Blender metres (Z up) and turn them into Unreal centimetres with the Y axis
// flipped; the helpers below do that. Everything game-specific (viewpoints, help text, the list of hidden
// mosaics, what counts as open air in a leak test) is handed in by the game module.

#pragma once

#include "CoreMinimal.h"
#include "Modules/ModuleManager.h"

MONUMENTS_API DECLARE_LOG_CATEGORY_EXTERN(LogMonuments, Log, All);

namespace Monuments
{
	/** Blender metres (Z up) to Unreal centimetres (Y flipped), and back. */
	inline FVector FromBlender(const FVector& M) { return FVector(M.X, -M.Y, M.Z) * 100.0; }
	inline FVector ToBlender(const FVector& Cm) { return FVector(Cm.X, -Cm.Y, Cm.Z) / 100.0; }

	/** -<Prefix><Name> on the command line; -<Prefix><Name>=<value> read into Out. */
	MONUMENTS_API bool Flag(const FString& Prefix, const TCHAR* Name);
	MONUMENTS_API bool Value(const FString& Prefix, const TCHAR* Name, FString& Out);
	MONUMENTS_API bool Value(const FString& Prefix, const TCHAR* Name, float& Out);
	MONUMENTS_API bool Value(const FString& Prefix, const TCHAR* Name, int32& Out);

	/** Appends a line to a text file (tests write their own reports: shipping builds write no log). */
	MONUMENTS_API void AppendLine(const FString& File, const FString& Line);
}

class FMonumentsModule : public IModuleInterface
{
};
