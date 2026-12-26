#include "MonumentsHUD.h"

#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "MonumentsInvaders.h"
#include "MonumentsVisitor.h"

void AMonumentsHUD::DrawHUD()
{
	Super::DrawHUD();
	const AMonumentsVisitor* Visitor = Cast<AMonumentsVisitor>(GetOwningPawn());
	if (!Visitor || !Canvas)
	{
		return;
	}
	const AMonumentsInvaders* Inv = Visitor->GetInvaders();
	UFont* Font = GEngine->GetMediumFont();
	const float Scale = FMath::Max(1.0f, Canvas->ClipY / 1080.0f);
	const float Line = 22.0f * Scale;
	const float X = 40.0f * Scale;
	const FLinearColor Ink(0.95f, 0.9f, 0.8f);

	if (Visitor->bShowHelp && !Visitor->IsTesting())
	{
		TArray<FString> Lines = Visitor->HelpLines;
		if (Inv && Inv->Num() > 0)
		{
			Lines.Add(TEXT(""));
			Lines.Add(FString::Printf(TEXT("Invaders found: %d of %d"), Inv->NumFound(), Inv->Num()));
		}
		const float Top = 40.0f * Scale;
		DrawRect(FLinearColor(0.0f, 0.0f, 0.0f, 0.55f), X - 16.0f * Scale, Top - 12.0f * Scale, 640.0f * Scale, Lines.Num() * Line + 24.0f * Scale);
		for (int32 i = 0; i < Lines.Num(); ++i)
		{
			DrawText(Lines[i], Ink, X, Top + i * Line, Font, Scale);
		}
	}

	// a find: one short line above the status, fading out
	if (Inv && !Inv->LastFound.IsEmpty())
	{
		const float Age = GetWorld()->GetRealTimeSeconds() - Inv->LastFoundTime;
		if (Age >= 0.0f && Age < FoundSeconds)
		{
			const float A = FMath::Clamp((FoundSeconds - Age) / 0.8f, 0.0f, 1.0f);
			const FString Text = FString::Printf(TEXT("Invader found: %d of %d"), Inv->NumFound(), Inv->Num());
			float W = 0.0f, H = 0.0f;
			GetTextSize(Text, W, H, Font, Scale);
			const float Y = Canvas->ClipY - 92.0f * Scale;
			DrawRect(FLinearColor(0.0f, 0.0f, 0.0f, 0.45f * A), X - 10.0f * Scale, Y - 5.0f * Scale, W + 20.0f * Scale, H + 10.0f * Scale);
			DrawText(Text, FLinearColor(1.0f, 0.86f, 0.45f, A), X, Y, Font, Scale);
		}
	}

	if (Visitor->IsTesting() && !Visitor->IsViewTouring())   // the view tour shoots views as a player sees them
	{
		return;
	}
	// -NoStatusLine: the browser page's touch controls say it instead (too small to read on a phone, and it names keys)
	static const bool bNoStatus = FParse::Param(FCommandLine::Get(), TEXT("NoStatusLine"));
	if (bNoStatus)
	{
		return;
	}
	const FString Extra = StatusExtra ? StatusExtra() : FString();
	const FString Status = StatusLine ? StatusLine() : FString::Printf(TEXT("%s%s   |   %s   |   zoom %.1fx%s   |   H help"),
		Extra.IsEmpty() ? TEXT("") : *(Extra + TEXT("   |   ")), *Visitor->GetViewpointName(), Visitor->IsFlying() ? TEXT("flying") : TEXT("walking"),
		Visitor->GetZoom(), Visitor->GetExposureOffset() != 0.0f ? *FString::Printf(TEXT("   |   brightness %+.1f"), Visitor->GetExposureOffset()) : TEXT(""));
	DrawText(Status, FLinearColor(0.95f, 0.9f, 0.8f, 0.8f), X, Canvas->ClipY - 50.0f * Scale, Font, Scale);
}
