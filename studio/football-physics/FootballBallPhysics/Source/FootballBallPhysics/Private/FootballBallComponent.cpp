#include "FootballBallComponent.h"

#include "Components/PrimitiveComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "DrawDebugHelpers.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Character.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/Pawn.h"
#include "HAL/IConsoleManager.h"
#include "Net/UnrealNetwork.h"

DEFINE_LOG_CATEGORY_STATIC(LogFootballBall, Log, All);

static TAutoConsoleVariable<int32> CVarBallDebug(TEXT("fb.BallDebug"), 0,
	TEXT("Football ball debug: 0 off, 1 trail + predicted path + contacts, 2 also player capsules and HUD text."));
static TAutoConsoleVariable<int32> CVarBallLog(TEXT("fb.BallLog"), 0,
	TEXT("1 = log every ball contact (part, speed in/out, impulse) and a report per shot. 2 = also log the ball state every tick."));

namespace
{
	EFBPart ToSim(EBallTouchPart P) { return static_cast<EFBPart>(static_cast<uint8>(P)); }
	EBallTouchPart ToBP(EFBPart P) { return static_cast<EBallTouchPart>(static_cast<uint8>(P)); }

	FBallBoneCapsule MakeCap(const TCHAR* A, const TCHAR* B, float R, EBallTouchPart Part)
	{
		FBallBoneCapsule C;
		C.BoneA = FName(A); C.BoneB = FName(B); C.RadiusCm = R; C.Part = Part;
		return C;
	}

	const TCHAR* PartName(EFBPart P)
	{
		switch (P)
		{
		case EFBPart::Ground: return TEXT("Ground");
		case EFBPart::Foot: return TEXT("Foot");
		case EFBPart::Leg: return TEXT("Leg");
		case EFBPart::Body: return TEXT("Body");
		case EFBPart::Head: return TEXT("Head");
		case EFBPart::Arm: return TEXT("Arm");
		case EFBPart::Post: return TEXT("Post");
		case EFBPart::Net: return TEXT("Net");
		default: return TEXT("Wall");
		}
	}
}

UFootballBallComponent::UFootballBallComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PostPhysics;   // bones of this frame are posed
	SetIsReplicatedByDefault(true);

	// Manny / UEFN mannequin (SK_UEFN_Mannequin) bones
	BoneCapsules = {
		MakeCap(TEXT("pelvis"), TEXT("spine_05"), 17.f, EBallTouchPart::Body),
		MakeCap(TEXT("head"), TEXT("head"), 11.f, EBallTouchPart::Head),
		MakeCap(TEXT("thigh_l"), TEXT("calf_l"), 8.f, EBallTouchPart::Leg),
		MakeCap(TEXT("thigh_r"), TEXT("calf_r"), 8.f, EBallTouchPart::Leg),
		MakeCap(TEXT("calf_l"), TEXT("foot_l"), 6.f, EBallTouchPart::Leg),
		MakeCap(TEXT("calf_r"), TEXT("foot_r"), 6.f, EBallTouchPart::Leg),
		MakeCap(TEXT("foot_l"), TEXT("ball_l"), 5.f, EBallTouchPart::Foot),
		MakeCap(TEXT("foot_r"), TEXT("ball_r"), 5.f, EBallTouchPart::Foot),
		MakeCap(TEXT("upperarm_l"), TEXT("lowerarm_l"), 5.f, EBallTouchPart::Arm),
		MakeCap(TEXT("upperarm_r"), TEXT("lowerarm_r"), 5.f, EBallTouchPart::Arm),
		MakeCap(TEXT("lowerarm_l"), TEXT("hand_l"), 4.5f, EBallTouchPart::Arm),
		MakeCap(TEXT("lowerarm_r"), TEXT("hand_r"), 4.5f, EBallTouchPart::Arm),
	};
}

void UFootballBallComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(UFootballBallComponent, NetState);
	DOREPLIFETIME(UFootballBallComponent, LastToucher);
}

double UFootballBallComponent::Now() const
{
	const UWorld* W = GetWorld();
	if (!W) return 0.0;
	if (const AGameStateBase* GS = W->GetGameState()) return GS->GetServerWorldTimeSeconds();
	return W->GetTimeSeconds();
}

void UFootballBallComponent::BeginPlay()
{
	Super::BeginPlay();
	AActor* Owner = GetOwner();
	if (UPrimitiveComponent* Prim = Cast<UPrimitiveComponent>(Owner->GetRootComponent()))
	{
		Prim->SetSimulatePhysics(false);       // this component moves the ball now
		Prim->SetEnableGravity(false);
		Prim->SetCollisionEnabled(ECollisionEnabled::QueryOnly);
		Prim->SetCollisionResponseToChannel(ECC_Pawn, ECR_Overlap);   // players run through; the sim deflects the ball
	}
	Owner->SetReplicateMovement(false);       // NetState replaces movement replication
	SyncParams();
	Sim.State.P = Owner->GetActorLocation() / 100.0;
	SpinRotation = Owner->GetActorQuat();
	LastAppliedCm = Owner->GetActorLocation();
	UpdateGroundHeight();
	if (Sim.State.P.Z <= Sim.GroundZ + Sim.Params.Radius + 0.01)
	{
		Sim.State.P.Z = Sim.GroundZ + Sim.Params.Radius;
		Sim.State.bGrounded = true;
	}
	WriteNetState();
}

void UFootballBallComponent::SyncParams()
{
	FFBParams& P = Sim.Params;
	P.Mass = MassKg;
	P.Radius = RadiusCm / 100.0;
	P.MagnusK = MagnusScale;
	P.GroundELow = GroundRestitutionSlow;
	P.GroundEHigh = GroundRestitutionFast;
	P.GroundMu = GroundFriction;
	P.GroundImpactMu = GroundImpactFriction;
	P.RollingMu = RollingResistance;
	P.RollingLin = RollingSpeedDrag;
	Sim.bDrag = bUseDrag;
	Sim.bMagnus = bUseMagnus;
}

// ------------------------------------------------------------------ tick
void UFootballBallComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	AActor* Owner = GetOwner();
	if (!Owner || DeltaTime <= 0.f) return;
	const float Dt = FMath::Min(DeltaTime, 0.1f);

	// Something else moved the actor (compared with where WE last put it). A big jump (goal reset)
	// is a teleport and clears velocity; a small one (gameplay snapping the ball to a foot) only
	// shifts it and keeps the velocity. Server only: clients follow NetState, and comparing against
	// the freshly replicated sim state made clients teleport back to their old spot after a goal reset.
	const FVector Actual = Owner->GetActorLocation();
	const double Jump = Owner->HasAuthority() ? FVector::Dist(Actual, LastAppliedCm) : 0.0;
	if (Jump > 5.0)
	{
		if (Jump > TeleportThresholdCm)
		{
			UE_LOG(LogFootballBall, Log, TEXT("Ball moved externally by %.0f cm: teleport, velocity cleared"), Jump);
			Teleport(Actual);
		}
		else
		{
			UE_LOG(LogFootballBall, Verbose, TEXT("Ball moved externally by %.0f cm: position adopted, velocity kept"), Jump);
			Sim.State.P = Actual / 100.0;
			Sim.State.bAsleep = false;
			VisualOffsetCm = FVector::ZeroVector;
		}
	}
	const FVector PrevCm = Sim.State.P * 100.0;

	SyncParams();
	UpdateGroundHeight();
	GatherCapsules(Dt);
	const FVector From = Sim.State.P;
	Sim.Step(Dt, FrameCapsules);
	if (bSweepWorld) SweepWorld(From);
	DispatchContacts();
	ApplyToActor(Dt);
	if (Owner->HasAuthority()) WriteNetState();
	CheckStall(PrevCm, Dt);
	if (Shot.bActive)
	{
		Shot.PeakCm = FMath::Max(Shot.PeakCm, (float)((Sim.State.P.Z - Sim.GroundZ - Sim.Params.Radius) * 100.0));
		if (Now() - Shot.StartTime > 4.0) FinishShot(TEXT("4 s"));
	}
	if (CVarBallLog.GetValueOnGameThread() >= 2)
	{
		UE_LOG(LogFootballBall, Log, TEXT("Ball t=%.3f dt=%.4f p=(%.0f %.0f %.0f) v=%.0f km/h w=%.0f rpm ground=%d sleep=%d gz=%.0f caps=%d"),
			Now(), Dt, Sim.State.P.X * 100.0, Sim.State.P.Y * 100.0, Sim.State.P.Z * 100.0, GetSpeedKmh(),
			Sim.State.W.Size() * 60.0 / (2.0 * PI), (int32)Sim.State.bGrounded, (int32)Sim.State.bAsleep, Sim.GroundZ * 100.0, FrameCapsules.Num());
	}

	const double T = Now();
	Trail.Add({ Sim.State.P * 100.0, (float)GetSpeedKmh(), T });
	while (Trail.Num() > 0 && (T - Trail[0].Time > DebugTrailSeconds || Trail.Num() > 900)) Trail.RemoveAt(0);

#if ENABLE_DRAW_DEBUG
	const int32 Level = FMath::Max(bDrawDebug ? 1 : 0, CVarBallDebug.GetValueOnGameThread());
	if (Level > 0) DrawDebug(Level);
#endif
}

void UFootballBallComponent::UpdateGroundHeight()
{
	const FVector P = Sim.State.P * 100.0;
	FHitResult Hit;
	if (FirstBlockingHit(P + FVector(0, 0, 1), P - FVector(0, 0, 2000), 0.f, false, Hit)
		&& Hit.ImpactNormal.Z > 0.7)
	{
		Sim.GroundZ = Hit.ImpactPoint.Z / 100.0;
	}
	else
	{
		Sim.GroundZ = -1000.0;   // nothing below: keep falling
	}
}

void UFootballBallComponent::GatherCapsules(float DeltaTime)
{
	FrameCapsules.Reset();
	CapsuleOwners.Reset();
	if (!bCollideWithPlayers) return;
	const FVector BallCm = Sim.State.P * 100.0;
	const double Reach = PlayerSearchRadiusCm + Sim.State.V.Size() * 100.0 * DeltaTime;
	const double T = GetWorld()->GetTimeSeconds();
	const bool bKickerIgnored = Now() < IgnoreKickerUntil;
	const int32 NB = BoneCapsules.Num();

	for (TActorIterator<APawn> It(GetWorld()); It; ++It)
	{
		APawn* Pawn = *It;
		if (FVector::DistSquared(Pawn->GetActorLocation(), BallCm) > Reach * Reach) continue;
		USkeletalMeshComponent* Mesh = nullptr;
		if (ACharacter* Char = Cast<ACharacter>(Pawn)) Mesh = Char->GetMesh();
		if (!Mesh) Mesh = Pawn->FindComponentByClass<USkeletalMeshComponent>();
		if (!Mesh) continue;

		FBoneCache& Cache = BoneCache.FindOrAdd(Mesh);
		const double Since = T - Cache.Time;
		const bool bHavePrev = Cache.Prev.Num() == NB * 2 && Since > KINDA_SMALL_NUMBER && Since < 0.2;
		const FVector PawnVel = Pawn->GetVelocity();
		const bool bSkip = bKickerIgnored && IgnoredKicker.Get() == Pawn;
		const int32 OwnerIdx = CapsuleOwners.Add(Pawn);

		TArray<FVector> BonePos;
		BonePos.SetNum(NB * 2);
		for (int32 i = 0; i < NB; ++i)
		{
			const FBallBoneCapsule& Def = BoneCapsules[i];
			if (Mesh->GetBoneIndex(Def.BoneA) == INDEX_NONE || Mesh->GetBoneIndex(Def.BoneB) == INDEX_NONE) continue;
			const FVector A = Mesh->GetBoneLocation(Def.BoneA);
			const FVector B = Mesh->GetBoneLocation(Def.BoneB);
			BonePos[2 * i] = A;
			BonePos[2 * i + 1] = B;
			if (bSkip) continue;
			// bone velocity from last frame (a swinging foot hits harder than a planted leg)
			const FVector VA = bHavePrev ? ((A - Cache.Prev[2 * i]) / Since).GetClampedToMaxSize(4000.0) : PawnVel;
			const FVector VB = bHavePrev ? ((B - Cache.Prev[2 * i + 1]) / Since).GetClampedToMaxSize(4000.0) : PawnVel;
			FFBCapsule Cap;
			Cap.A = A / 100.0; Cap.B = B / 100.0;
			Cap.VA = VA / 100.0; Cap.VB = VB / 100.0;
			Cap.Radius = Def.RadiusCm / 100.0;
			Cap.Part = ToSim(Def.Part);
			Cap.Owner = OwnerIdx;
			FrameCapsules.Add(Cap);
		}
		Cache.Prev = MoveTemp(BonePos);
		Cache.Time = T;
	}
}

bool UFootballBallComponent::FirstBlockingHit(const FVector& Start, const FVector& End, float SphereRadius, bool bSweep, FHitResult& OutHit) const
{
	// Object-type queries also return trigger volumes (goal TriggerBoxes, QueryOnly overlaps).
	// Keep only components that BLOCK the ball's own object type.
	FCollisionQueryParams Q(SCENE_QUERY_STAT(FootballBallWorld), false, GetOwner());
	FCollisionObjectQueryParams Obj;
	Obj.AddObjectTypesToQuery(ECC_WorldStatic);
	Obj.AddObjectTypesToQuery(ECC_WorldDynamic);
	const UPrimitiveComponent* Root = Cast<UPrimitiveComponent>(GetOwner()->GetRootComponent());
	const ECollisionChannel BallType = Root ? Root->GetCollisionObjectType() : ECC_PhysicsBody;
	TArray<FHitResult> Hits;
	if (bSweep)
		GetWorld()->SweepMultiByObjectType(Hits, Start, End, FQuat::Identity, Obj, FCollisionShape::MakeSphere(SphereRadius), Q);
	else
		GetWorld()->LineTraceMultiByObjectType(Hits, Start, End, Obj, Q);
	for (const FHitResult& H : Hits)   // sorted nearest first
	{
		const UPrimitiveComponent* C = H.GetComponent();
		if (!C || C->GetCollisionResponseToChannel(BallType) != ECR_Block) continue;
		if (!C->IsQueryCollisionEnabled()) continue;
		OutHit = H;
		return true;
	}
	return false;
}

void UFootballBallComponent::SweepWorld(const FVector& FromM)
{
	const FVector Start = FromM * 100.0;
	const FVector End = Sim.State.P * 100.0;
	if (FVector::DistSquared(Start, End) < 0.01) return;
	FHitResult Hit;
	if (!FirstBlockingHit(Start, End, RadiusCm * 0.98f, true, Hit)) return;

	const FVector N = Hit.ImpactNormal;
	// The sim's ground plane handles the pitch. Also ignore low lips on the floor (painted line
	// meshes ~2 cm high): their side faces must not act as walls for a rolling ball.
	const double HitHeight = Hit.ImpactPoint.Z / 100.0 - Sim.GroundZ;
	const bool bIsFloor = (N.Z > 0.7 && HitHeight < 0.05) || HitHeight < Sim.Params.Radius * 0.3;
	if (bIsFloor) return;

	EFBPart Part = EFBPart::Wall;
	const UPrimitiveComponent* HitComp = Hit.GetComponent();
	const AActor* HitActor = Hit.GetActor();
	if ((HitComp && HitComp->ComponentHasTag(TEXT("Net"))) || (HitActor && HitActor->ActorHasTag(TEXT("Net")))) Part = EFBPart::Net;
	else if ((HitComp && HitComp->ComponentHasTag(TEXT("Post"))) || (HitActor && HitActor->ActorHasTag(TEXT("Post")))) Part = EFBPart::Post;

	if (Hit.bStartPenetrating)
	{
		Sim.State.P += Hit.Normal * ((Hit.PenetrationDepth + 0.1) / 100.0);
	}
	else
	{
		Sim.State.P = Hit.Location / 100.0 + N * 0.002;
	}
	const double VIn = Sim.State.V.Size();
	const double Jn = Sim.ResolveSurface(N, FVector::ZeroVector, FBPartMaterial(Part));
	if (Jn > 0.0)
	{
		FFBContact C;
		C.Time = Sim.Time; C.Part = Part; C.Point = Hit.ImpactPoint / 100.0; C.Normal = N;
		C.Impulse = Jn; C.SpeedIn = VIn; C.SpeedOut = Sim.State.V.Size();
		Sim.Contacts.Add(C);
	}
}

void UFootballBallComponent::DispatchContacts()
{
	const bool bLog = CVarBallLog.GetValueOnGameThread() > 0;
	for (int32 i = 0; i < Sim.Contacts.Num(); ++i)
	{
		const FFBContact& C = Sim.Contacts[i];
		AActor* Toucher = CapsuleOwners.IsValidIndex(C.Owner) ? CapsuleOwners[C.Owner].Get() : nullptr;
		if (Toucher && GetOwner()->HasAuthority()) LastToucher = Toucher;
		if (bLog)
		{
			UE_LOG(LogFootballBall, Log, TEXT("Ball contact %s by %s: %.0f -> %.0f km/h, impulse %.2f N*s"),
				PartName(C.Part), Toucher ? *Toucher->GetName() : TEXT("-"), C.SpeedIn * 3.6, C.SpeedOut * 3.6, C.Impulse);
		}
		RecentContacts.Add({ C, Now() });
		if (Shot.bActive) FinishShot(PartName(C.Part));
		OnBallTouched.Broadcast(Toucher, ToBP(C.Part), C.Point * 100.0, (float)C.Impulse, (float)(C.SpeedOut * 3.6));
	}
	Sim.Contacts.Reset();
	const double T = Now();
	while (RecentContacts.Num() > 0 && (T - RecentContacts[0].WorldTime > 3.0 || RecentContacts.Num() > 24)) RecentContacts.RemoveAt(0);
}

void UFootballBallComponent::ApplyToActor(float DeltaTime)
{
	const FVector W = Sim.State.W;
	const double Angle = W.Size() * DeltaTime;
	if (Angle > 1e-6)
	{
		SpinRotation = FQuat(W.GetSafeNormal(), Angle) * SpinRotation;
		SpinRotation.Normalize();
	}
	VisualOffsetCm *= FMath::Exp(-DeltaTime / 0.1);   // smooth out network corrections
	if (VisualOffsetCm.SizeSquared() < 0.01) VisualOffsetCm = FVector::ZeroVector;
	GetOwner()->SetActorLocationAndRotation(Sim.State.P * 100.0 + VisualOffsetCm, SpinRotation, false, nullptr, ETeleportType::TeleportPhysics);
	LastAppliedCm = GetOwner()->GetActorLocation();
}

// ------------------------------------------------------------------ network
void UFootballBallComponent::WriteNetState()
{
	NetState.PosCm = Sim.State.P * 100.0;
	NetState.VelCmS = Sim.State.V * 100.0;
	NetState.SpinRadS = Sim.State.W;
	NetState.ServerTime = (float)Now();
	NetState.bGrounded = Sim.State.bGrounded;
	NetState.bAsleep = Sim.State.bAsleep;
}

void UFootballBallComponent::OnRep_NetState()
{
	const FVector RenderedCm = Sim.State.P * 100.0 + VisualOffsetCm;
	Sim.State.P = FVector(NetState.PosCm) / 100.0;
	Sim.State.V = FVector(NetState.VelCmS) / 100.0;
	Sim.State.W = FVector(NetState.SpinRadS);
	Sim.State.bGrounded = NetState.bGrounded;
	Sim.State.bAsleep = NetState.bAsleep;
	// catch up the server state to now (latency), then hide the jump with a decaying offset
	const double Lag = FMath::Clamp(Now() - (double)NetState.ServerTime, 0.0, 0.25);
	if (Lag > 0.001) Sim.Step(Lag, FrameCapsules);
	Sim.Contacts.Reset();
	VisualOffsetCm = RenderedCm - Sim.State.P * 100.0;
	if (VisualOffsetCm.Size() > 150.0)   // too far (goal reset, big correction): snap
	{
		VisualOffsetCm = FVector::ZeroVector;
		Trail.Reset();
	}
}

// ------------------------------------------------------------------ gameplay API
void UFootballBallComponent::MarkKicked(AActor* Kicker)
{
	if (Kicker)
	{
		LastToucher = Kicker;
		IgnoredKicker = Kicker;
		IgnoreKickerUntil = Now() + IgnoreKickerSeconds;
	}
	if (GetOwner()->HasAuthority())
	{
		WriteNetState();
		GetOwner()->ForceNetUpdate();
	}
}

void UFootballBallComponent::Kick(FVector VelocityCmS, FVector SpinRadS, AActor* Kicker)
{
	const FVector Before = Sim.State.V;
	Sim.Kick(VelocityCmS / 100.0, SpinRadS);
	MarkKicked(Kicker);
	StartShot(Kicker);
	const double J = (Sim.State.V - Before).Size() * Sim.Params.Mass;
	OnBallTouched.Broadcast(Kicker, EBallTouchPart::Foot, Sim.State.P * 100.0, (float)J, GetSpeedKmh());
}

void UFootballBallComponent::KickToward(FVector Direction, float SpeedKmh, float LiftDeg, float CurlRadS, float TopspinRadS, AActor* Kicker)
{
	FVector Fwd = FVector(Direction.X, Direction.Y, 0.0).GetSafeNormal();
	if (Fwd.IsNearlyZero()) Fwd = Kicker ? Kicker->GetActorForwardVector().GetSafeNormal2D() : FVector::ForwardVector;
	const FVector Right = FVector::CrossProduct(FVector::UpVector, Fwd);   // spin about Up curls toward Right
	const double Lift = FMath::DegreesToRadians(LiftDeg);
	const FVector Vel = (Fwd * FMath::Cos(Lift) + FVector::UpVector * FMath::Sin(Lift)) * (SpeedKmh / 3.6 * 100.0);
	const FVector Spin = FVector::UpVector * CurlRadS + Right * TopspinRadS;
	Kick(Vel, Spin, Kicker);
}

void UFootballBallComponent::KickWithFoot(FVector FootVelocityCmS, FVector HitOffsetCm, float FootMassKg, AActor* Kicker)
{
	const FFBContact C = Sim.KickWithFoot(FootVelocityCmS / 100.0, HitOffsetCm / 100.0, FMath::Max(FootMassKg, 0.1f));
	Sim.Contacts.Reset();   // broadcast here with the kicker attached
	MarkKicked(Kicker);
	StartShot(Kicker);
	OnBallTouched.Broadcast(Kicker, EBallTouchPart::Foot, C.Point * 100.0, (float)C.Impulse, (float)(C.SpeedOut * 3.6));
}

void UFootballBallComponent::ScaleVelocity(float Factor, AActor* Toucher)
{
	Sim.State.V *= Factor;
	Sim.State.W *= Factor;
	if (Toucher) LastToucher = Toucher;
	if (GetOwner()->HasAuthority()) { WriteNetState(); GetOwner()->ForceNetUpdate(); }
}

void UFootballBallComponent::Teleport(FVector LocationCm)
{
	Sim.State = FFBState();
	Sim.State.P = LocationCm / 100.0;
	VisualOffsetCm = FVector::ZeroVector;
	Trail.Reset();
	UpdateGroundHeight();
	if (Sim.State.P.Z <= Sim.GroundZ + Sim.Params.Radius + 0.01)
	{
		Sim.State.P.Z = Sim.GroundZ + Sim.Params.Radius;
		Sim.State.bGrounded = true;
	}
	GetOwner()->SetActorLocation(Sim.State.P * 100.0, false, nullptr, ETeleportType::TeleportPhysics);
	LastAppliedCm = GetOwner()->GetActorLocation();
	if (GetOwner()->HasAuthority()) { WriteNetState(); GetOwner()->ForceNetUpdate(); }
}

TArray<FVector> UFootballBallComponent::PredictPath(float Seconds, float StepSeconds) const
{
	TArray<FVector> Pts;
	Sim.Predict(Seconds, FMath::Max(StepSeconds, 0.005f), Pts);
	for (FVector& P : Pts) P *= 100.0;
	return Pts;
}

bool UFootballBallComponent::PredictLanding(float Seconds, FVector& OutLocationCm, float& OutTime) const
{
	FFootballBallSim Ghost = Sim;
	Ghost.Contacts.Reset();
	if (Ghost.State.bGrounded) { OutLocationCm = Ghost.State.P * 100.0; OutTime = 0.f; return true; }
	const TArray<FFBCapsule> None;
	const double Dt = 1.0 / 60.0;
	for (double T = 0.0; T < Seconds; T += Dt)
	{
		Ghost.Step(Dt, None);
		if (Ghost.Contacts.Num() > 0 || Ghost.State.bGrounded)
		{
			OutLocationCm = (Ghost.Contacts.Num() > 0 ? Ghost.Contacts[0].Point : Ghost.State.P) * 100.0;
			OutTime = (float)(T + Dt);
			return true;
		}
	}
	return false;
}

// ------------------------------------------------------------------ observing
void UFootballBallComponent::StartShot(AActor* Kicker)
{
	if (Shot.bActive) FinishShot(TEXT("new kick"));
	const float Kmh = GetSpeedKmh();
	if (Kmh < 20.f) return;   // dribble touches are not shots
	Shot.bActive = true;
	Shot.StartCm = Sim.State.P * 100.0;
	Shot.Dir = FVector(Sim.State.V.X, Sim.State.V.Y, 0.0).GetSafeNormal();
	Shot.StartTime = Now();
	Shot.LaunchKmh = Kmh;
	Shot.PeakCm = 0.f;
	Shot.SpinRpm = (float)(Sim.State.W.Size() * 60.0 / (2.0 * PI));
	Shot.Kicker = Kicker ? Kicker->GetName() : TEXT("-");
}

void UFootballBallComponent::FinishShot(const TCHAR* Reason)
{
	if (!Shot.bActive) return;
	Shot.bActive = false;
	const FVector D = Sim.State.P * 100.0 - Shot.StartCm;
	const FVector Right = FVector::CrossProduct(FVector::UpVector, Shot.Dir);
	const FString Txt = FString::Printf(TEXT("Shot by %s: %.0f km/h, %.0f rpm | peak %.2f m | %.1f m in %.2f s | curve %+.2f m | ended by %s"),
		*Shot.Kicker, Shot.LaunchKmh, Shot.SpinRpm, Shot.PeakCm / 100.f, FVector::DotProduct(D, Shot.Dir) / 100.0,
		Now() - Shot.StartTime, FVector::DotProduct(D, Right) / 100.0, Reason);
	if (CVarBallLog.GetValueOnGameThread() > 0) UE_LOG(LogFootballBall, Log, TEXT("%s"), *Txt);
	const bool bShow = bDrawDebug || CVarBallDebug.GetValueOnGameThread() > 0;
	if (bShow && GEngine) GEngine->AddOnScreenDebugMessage((uint64)GetUniqueID() + 1, 6.f, FColor::Cyan, Txt);
}

void UFootballBallComponent::CheckStall(const FVector& PrevCm, float DeltaTime)
{
	// A ball that "should" move (speed > 1 m/s, awake) but did not move this tick: report it once.
	const double Moved = FVector::Dist(PrevCm, Sim.State.P * 100.0);
	if (!Sim.State.bAsleep && Sim.State.V.Size() > 1.0 && Moved < 0.5)
	{
		StallSeconds += DeltaTime;
		if (StallSeconds > 0.2 && !bStallReported)
		{
			bStallReported = true;
			UE_LOG(LogFootballBall, Warning, TEXT("Ball stalled %.2f s at (%.0f %.0f %.0f): v=%.0f km/h ground=%d gz=%.0f caps=%d"),
				StallSeconds, Sim.State.P.X * 100.0, Sim.State.P.Y * 100.0, Sim.State.P.Z * 100.0, GetSpeedKmh(),
				(int32)Sim.State.bGrounded, Sim.GroundZ * 100.0, FrameCapsules.Num());
		}
	}
	else
	{
		StallSeconds = 0.0;
		bStallReported = false;
	}
}

// ------------------------------------------------------------------ debug
void UFootballBallComponent::DrawDebug(int32 Level) const
{
#if ENABLE_DRAW_DEBUG
	UWorld* W = GetWorld();
	// trail, coloured by speed (green slow -> red 120 km/h)
	for (int32 i = 1; i < Trail.Num(); ++i)
	{
		const float A = FMath::Clamp(Trail[i].SpeedKmh / 120.f, 0.f, 1.f);
		const FColor C = FLinearColor::LerpUsingHSV(FLinearColor::Green, FLinearColor::Red, A).ToFColor(true);
		DrawDebugLine(W, Trail[i - 1].Pos, Trail[i].Pos, C, false, -1.f, 0, 2.5f);
	}
	// predicted path (no players)
	if (!Sim.State.bAsleep)
	{
		const TArray<FVector> Path = PredictPath(DebugPredictSeconds, 1.f / 30.f);
		for (int32 i = 1; i < Path.Num(); i += 2) DrawDebugLine(W, Path[i - 1], Path[i], FColor::Yellow, false, -1.f, 0, 1.5f);
		FVector Land; float LandT;
		if (PredictLanding(DebugPredictSeconds, Land, LandT)) DrawDebugCircle(W, Land + FVector(0, 0, 1), 25.f, 24, FColor::Yellow, false, -1.f, 0, 2.f, FVector(1, 0, 0), FVector(0, 1, 0), false);
	}
	// contacts: white ground, red players, orange arm (handball), cyan world; arrow = normal * impulse
	for (const FDebugContact& D : RecentContacts)
	{
		const FColor C = D.C.Part == EFBPart::Ground ? FColor::White : D.C.Part == EFBPart::Arm ? FColor::Orange
			: (D.C.Part == EFBPart::Post || D.C.Part == EFBPart::Net || D.C.Part == EFBPart::Wall) ? FColor::Cyan : FColor::Red;
		const FVector P = D.C.Point * 100.0;
		DrawDebugSphere(W, P, 6.f, 8, C, false, -1.f, 0, 1.5f);
		DrawDebugDirectionalArrow(W, P, P + D.C.Normal * (20.0 + D.C.Impulse * 25.0), 8.f, C, false, -1.f, 0, 1.5f);
	}
	// velocity (green, 0.15 s of travel) and spin axis (magenta, 10 cm per 100 rpm)
	const FVector BallCm = Sim.State.P * 100.0;
	if (Sim.State.V.Size() > 0.2) DrawDebugDirectionalArrow(W, BallCm, BallCm + Sim.State.V * 15.0, 10.f, FColor::Green, false, -1.f, 0, 2.f);
	const double Rpm = Sim.State.W.Size() * 60.0 / (2.0 * PI);
	if (Rpm > 30.0) DrawDebugDirectionalArrow(W, BallCm, BallCm + Sim.State.W.GetSafeNormal() * (Rpm * 0.1), 8.f, FColor::Magenta, false, -1.f, 0, 2.f);
	if (Level >= 2)
	{
		for (const FDebugContact& D : RecentContacts)
		{
			if (D.C.Part == EFBPart::Ground) continue;
			DrawDebugString(W, D.C.Point * 100.0 + FVector(0, 0, 25), FString::Printf(TEXT("%s %.0f>%.0f"), PartName(D.C.Part),
				D.C.SpeedIn * 3.6, D.C.SpeedOut * 3.6), nullptr, FColor::Orange, 0.f, true, 1.f);
		}
		for (const FFBCapsule& Cap : FrameCapsules)
		{
			const FVector A = Cap.A * 100.0, B = Cap.B * 100.0;
			const FVector Axis = (B - A);
			const double Len = Axis.Size();
			const FQuat Rot = Len > 0.1 ? FQuat::FindBetweenNormals(FVector::UpVector, Axis / Len) : FQuat::Identity;
			const FColor C = Cap.Part == EFBPart::Arm ? FColor::Orange : Cap.Part == EFBPart::Foot ? FColor::Cyan : FColor::Blue;
			DrawDebugCapsule(W, (A + B) * 0.5, Len * 0.5 + Cap.Radius * 100.0, Cap.Radius * 100.0, Rot, C, false, -1.f, 0, 0.5f);
		}
		const FString Txt = FString::Printf(TEXT("%.0f km/h  %.0f rpm  h %.2f m%s"), GetSpeedKmh(),
			Sim.State.W.Size() * 60.0 / (2.0 * PI), Sim.State.P.Z - Sim.GroundZ - Sim.Params.Radius,
			Sim.State.bAsleep ? TEXT("  rest") : Sim.State.bGrounded ? TEXT("  rolling") : TEXT(""));
		DrawDebugString(W, Sim.State.P * 100.0 + FVector(0, 0, 40), Txt, nullptr, FColor::White, 0.f, true, 1.2f);
		if (GEngine)
		{
			GEngine->AddOnScreenDebugMessage((uint64)GetUniqueID(), 0.f, FColor::Yellow,
				FString::Printf(TEXT("Ball %s | last touch: %s"), *Txt, LastToucher ? *LastToucher->GetName() : TEXT("-")));
		}
	}
#endif
}
