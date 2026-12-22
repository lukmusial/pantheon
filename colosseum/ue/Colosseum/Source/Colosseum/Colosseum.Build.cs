using UnrealBuildTool;

public class Colosseum : ModuleRules
{
	public Colosseum(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "EnhancedInput", "RenderCore", "RHI", "Renderer",
			"AudioMixer", "AudioMixerCore", "AudioExtensions", "SignalProcessing", "PhysicsCore", "PhysicsControl", "Monuments", "GeometryCache", "Niagara" });
		// fount37: the fall's recorder (AColosseumDesktopWater -FountainRecord) builds a static mesh, in editor builds only
		if (Target.bBuildEditor)
		{
			PrivateDependencyModuleNames.AddRange(new string[] { "MeshDescription", "StaticMeshDescription" });
		}
		// crowd38: the front rows' grooms (AColosseumCrowd -ColosseumCrowdGrooms) and the library strands' export (ColosseumGrooms)
		PrivateDependencyModuleNames.Add("HairStrandsCore");
		// the browser version: the page bridge's ready (AColosseumTime loads the state not shown after it)
		if (Target.Platform.ToString() == "Wasm")
		{
			PrivateDependencyModuleNames.Add("WasmPage");
		}
	}
}
