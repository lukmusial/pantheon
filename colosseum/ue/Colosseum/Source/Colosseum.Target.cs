using UnrealBuildTool;

public class ColosseumTarget : TargetRules
{
	public ColosseumTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("Colosseum");
	}
}
