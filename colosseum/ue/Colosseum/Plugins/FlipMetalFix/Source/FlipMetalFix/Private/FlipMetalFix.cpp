// Workaround for Niagara Fluids (FLIP, gas) on Metal bindless (METAL_SM6, Apple silicon).
//
// UNiagaraDataInterfaceRasterizationGrid3D allocates its PF_R32_SINT volume texture with only
// ShaderResource | UAV (NiagaraDataInterfaceRasterizationGrid3D.cpp, PreStage) and then runs
// InterlockedAdd/Min/Max on it. Under Metal bindless the RHI adds MTL::TextureUsageShaderAtomic only
// for textures created with TexCreate_AtomicCompatible (MetalTexture.cpp, ConvertDescToUsage), so the
// atomics hit a texture Metal never prepared for atomics (and may keep losslessly compressed).
//
// The engine is not modified. At the end of every frame this module looks at every live
// RasterizationGrid3D proxy and swaps any grid texture that lacks TexCreate_AtomicCompatible for an
// identical pooled texture with the flag. Niagara clears the grid before every output stage, so the swap
// loses nothing; Niagara only reallocates when the grid is resized, after which the next frame swaps again.

#include "Modules/ModuleManager.h"
#include "Misc/CoreDelegates.h"
#include "HAL/IConsoleManager.h"
#include "UObject/UObjectIterator.h"
#include "RenderingThread.h"
#include "RenderTargetPool.h"
#include "NiagaraRenderGraphUtils.h"
#include "NiagaraDataInterfaceRasterizationGrid3D.h"

DEFINE_LOG_CATEGORY_STATIC(LogFlipMetalFix, Log, All);

namespace FlipMetalFixPrivate
{
	// Standard explicit-instantiation access to FNiagaraPooledRWTexture::Texture (private, no setter).
	template<typename TagT, typename TagT::Type Member>
	struct TPrivateAccess
	{
		friend typename TagT::Type GetMember(TagT) { return Member; }
	};

	struct FPooledTextureTag
	{
		using Type = TRefCountPtr<IPooledRenderTarget> FNiagaraPooledRWTexture::*;
		friend Type GetMember(FPooledTextureTag);
	};

	template struct TPrivateAccess<FPooledTextureTag, &FNiagaraPooledRWTexture::Texture>;

	static int32 GEnable = 1;
	static FAutoConsoleVariableRef CVarEnable(
		TEXT("fx.FlipMetalFix.Enable"),
		GEnable,
		TEXT("1: give Niagara RasterizationGrid3D textures TexCreate_AtomicCompatible (needed for texture atomics on Metal bindless). 0: leave them as Niagara made them."),
		ECVF_Default);

	static int32 GTotalSwaps = 0;

	static void OnEndFrame()
	{
		if (GEnable == 0)
		{
			return;
		}

		TArray<FNiagaraDataInterfaceProxyRasterizationGrid3D*> Proxies;
		for (TObjectIterator<UNiagaraDataInterfaceRasterizationGrid3D> It; It; ++It)
		{
			if (It->HasAnyFlags(RF_ClassDefaultObject | RF_ArchetypeObject) || !IsValid(*It))
			{
				continue;
			}
			if (FNiagaraDataInterfaceProxy* Proxy = It->GetProxy())
			{
				Proxies.Add(static_cast<FNiagaraDataInterfaceProxyRasterizationGrid3D*>(Proxy));
			}
		}
		if (Proxies.Num() == 0)
		{
			return;
		}

		ENQUEUE_RENDER_COMMAND(FlipMetalFixSwap)(
			[Proxies = MoveTemp(Proxies)](FRHICommandListImmediate& RHICmdList)
			{
				for (FNiagaraDataInterfaceProxyRasterizationGrid3D* Proxy : Proxies)
				{
					for (TPair<FNiagaraSystemInstanceID, RasterizationGrid3DRWInstanceData>& Pair : Proxy->SystemInstancesToProxyData)
					{
						TRefCountPtr<IPooledRenderTarget>& Pooled = Pair.Value.RasterizationTexture.*GetMember(FPooledTextureTag());
						if (!Pooled.IsValid() || Pooled->GetRHI() == nullptr)
						{
							continue;
						}
						FRHITextureCreateInfo Desc = Pooled->GetRHI()->GetDesc();
						if (EnumHasAnyFlags(Desc.Flags, TexCreate_AtomicCompatible))
						{
							continue;
						}
						Desc.Flags |= TexCreate_AtomicCompatible;
						TRefCountPtr<IPooledRenderTarget> Replacement = GRenderTargetPool.FindFreeElement(RHICmdList, Desc, TEXT("NiagaraRasterizationGrid3D::IntGridAtomic"));
						if (Replacement.IsValid())
						{
							Pooled = Replacement;
							++GTotalSwaps;
							UE_LOG(LogFlipMetalFix, Log, TEXT("FlipMetalFix: swapped RasterizationGrid3D texture %dx%dx%d for an atomic-compatible one (total %d)"),
								Desc.Extent.X, Desc.Extent.Y, Desc.Depth, GTotalSwaps);
						}
					}
				}
			});
	}
}

class FFlipMetalFixModule : public IModuleInterface
{
public:
	virtual void StartupModule() override
	{
		Handle = FCoreDelegates::OnEndFrame.AddStatic(&FlipMetalFixPrivate::OnEndFrame);
		UE_LOG(LogFlipMetalFix, Log, TEXT("FlipMetalFix: active (fx.FlipMetalFix.Enable=%d)"), FlipMetalFixPrivate::GEnable);
	}

	virtual void ShutdownModule() override
	{
		FCoreDelegates::OnEndFrame.Remove(Handle);
	}

private:
	FDelegateHandle Handle;
};

IMPLEMENT_MODULE(FFlipMetalFixModule, FlipMetalFix)
