// UFootballBallComponent: put it on the ball actor (BP_FootBall). It turns off Chaos
// simulation on the ball's root and moves the ball itself with FFootballBallSim:
// drag + Magnus + spin, grass bounce/roll, deflection off players' bone capsules,
// sweeps against world geometry (posts, net, boards), server-authoritative replication,
// and debug drawing (console: fb.BallDebug 1 / 2, fb.BallLog 1).
// Units at this API: centimetres, cm/s, rad/s, km/h where named.
#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Engine/HitResult.h"
#include "Engine/NetSerialization.h"
#include "FootballBallSim.h"
#include "FootballBallComponent.generated.h"

class USkeletalMeshComponent;

UENUM(BlueprintType)
enum class EBallTouchPart : uint8
{
	Ground, Foot, Leg, Body, Head, Arm, Post, Net, Wall
};

USTRUCT(BlueprintType)
struct FBallBoneCapsule
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball") FName BoneA;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball") FName BoneB;   // same as BoneA = sphere
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball") float RadiusCm = 8.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball") EBallTouchPart Part = EBallTouchPart::Body;
};

USTRUCT()
struct FBallNetState
{
	GENERATED_BODY()

	UPROPERTY() FVector_NetQuantize100 PosCm;
	UPROPERTY() FVector_NetQuantize100 VelCmS;
	UPROPERTY() FVector_NetQuantize100 SpinRadS;
	UPROPERTY() float ServerTime = 0.f;
	UPROPERTY() bool bGrounded = false;
	UPROPERTY() bool bAsleep = false;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE_FiveParams(FOnBallTouched, AActor*, Toucher, EBallTouchPart, Part,
	FVector, LocationCm, float, ImpulseNs, float, SpeedOutKmh);

UCLASS(ClassGroup = (Football), meta = (BlueprintSpawnableComponent))
class FOOTBALLBALLPHYSICS_API UFootballBallComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UFootballBallComponent();

	// ---------------- tuning (defaults = FIFA size 5 ball on natural grass)
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Physics") float MassKg = 0.43f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Physics") float RadiusCm = 11.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Physics") bool bUseDrag = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Physics") bool bUseMagnus = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Physics", meta = (ClampMin = "0")) float MagnusScale = 1.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Ground") float GroundRestitutionSlow = 0.70f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Ground") float GroundRestitutionFast = 0.50f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Ground") float GroundFriction = 0.55f;
	/** Friction during a bounce. Higher = grass bites more (FIFA angle-ball speed ratio 45-70 %). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Ground") float GroundImpactFriction = 0.85f;
	/** Rolling resistance coefficient: constant deceleration = this * g. Turf ~0.05, long grass ~0.09. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Ground") float RollingResistance = 0.08f;
	/** Extra grass drag that grows with speed (1/s). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Ground") float RollingSpeedDrag = 0.10f;

	// ---------------- players
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Players") bool bCollideWithPlayers = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Players") float PlayerSearchRadiusCm = 350.f;
	/** Bone pairs turned into capsules on every pawn's skeletal mesh. Defaults use Manny / UEFN mannequin bones. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Players") TArray<FBallBoneCapsule> BoneCapsules;
	/** After Kick/KickWithFoot the kicker's own capsules are ignored this long, so the follow-through does not re-hit the ball. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Players") float IgnoreKickerSeconds = 0.15f;

	// ---------------- world (posts, net, boards). Tag a component "Net" or "Post" to pick its material.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|World") bool bSweepWorld = true;

	// ---------------- observing
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Debug") bool bDrawDebug = false;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Debug") float DebugPredictSeconds = 2.5f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Debug") float DebugTrailSeconds = 4.f;
	/** If something else moves the ball actor further than this (SetActorLocation, goal reset), it is a teleport and
	 *  velocity is cleared. Smaller external moves only shift the ball and keep its velocity. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Ball|Debug") float TeleportThresholdCm = 100.f;

	UPROPERTY(BlueprintAssignable, Category = "Ball") FOnBallTouched OnBallTouched;
	UPROPERTY(Replicated, BlueprintReadOnly, Category = "Ball") TObjectPtr<AActor> LastToucher;

	// ---------------- gameplay API (call on the server)
	/** Set velocity (cm/s) and spin (rad/s). Spin about world Z > 0 curls the ball to the right of its travel; spin about the right axis > 0 is topspin. */
	UFUNCTION(BlueprintCallable, Category = "Ball") void Kick(FVector VelocityCmS, FVector SpinRadS, AActor* Kicker);
	/** Shot helper: direction (flattened), speed, lift angle, curl (+ right) and topspin (- = backspin), all spin in rad/s (10 rad/s ~ 95 rpm). */
	UFUNCTION(BlueprintCallable, Category = "Ball") void KickToward(FVector Direction, float SpeedKmh, float LiftDeg, float CurlRadS, float TopspinRadS, AActor* Kicker);
	/** Physical strike: a foot moving at FootVelocityCmS hits the ball at BallCentre + HitOffsetCm. Off-centre hits make curl/backspin by themselves. */
	UFUNCTION(BlueprintCallable, Category = "Ball") void KickWithFoot(FVector FootVelocityCmS, FVector HitOffsetCm, float FootMassKg, AActor* Kicker);
	/** Multiply velocity and spin (first touch / receive damping, e.g. 0.15). */
	UFUNCTION(BlueprintCallable, Category = "Ball") void ScaleVelocity(float Factor, AActor* Toucher);
	UFUNCTION(BlueprintCallable, Category = "Ball") void Teleport(FVector LocationCm);

	UFUNCTION(BlueprintPure, Category = "Ball") FVector GetVelocityCmS() const { return Sim.State.V * 100.0; }
	UFUNCTION(BlueprintPure, Category = "Ball") FVector GetSpinRadS() const { return Sim.State.W; }
	UFUNCTION(BlueprintPure, Category = "Ball") float GetSpeedKmh() const { return (float)(Sim.State.V.Size() * 3.6); }
	UFUNCTION(BlueprintPure, Category = "Ball") bool IsGrounded() const { return Sim.State.bGrounded; }
	/** Future path ignoring players (cm). Use for AI interception, GK reach, aim assist. */
	UFUNCTION(BlueprintCallable, Category = "Ball") TArray<FVector> PredictPath(float Seconds, float StepSeconds = 0.033f) const;
	/** Where the ball will first be at or below HeightCm within Seconds; returns false if never. */
	UFUNCTION(BlueprintCallable, Category = "Ball") bool PredictLanding(float Seconds, FVector& OutLocationCm, float& OutTime) const;

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

protected:
	virtual void BeginPlay() override;

	UPROPERTY(ReplicatedUsing = OnRep_NetState) FBallNetState NetState;
	UFUNCTION() void OnRep_NetState();

private:
	FFootballBallSim Sim;
	FQuat SpinRotation = FQuat::Identity;
	FVector VisualOffsetCm = FVector::ZeroVector;
	FVector LastAppliedCm = FVector::ZeroVector;   // where this component last put the actor
	TWeakObjectPtr<AActor> IgnoredKicker;
	double IgnoreKickerUntil = -1.0;

	struct FBoneCache { TArray<FVector> Prev; double Time = -1.0; };
	TMap<TWeakObjectPtr<USkeletalMeshComponent>, FBoneCache> BoneCache;
	TArray<TWeakObjectPtr<AActor>> CapsuleOwners;     // index = FFBCapsule::Owner this frame
	TArray<FFBCapsule> FrameCapsules;

	struct FTrailPoint { FVector Pos; float SpeedKmh; double Time; };
	TArray<FTrailPoint> Trail;
	struct FDebugContact { FFBContact C; double WorldTime; };
	struct FShotTrack
	{
		bool bActive = false;
		FVector StartCm = FVector::ZeroVector;
		FVector Dir = FVector::ForwardVector;
		double StartTime = 0.0;
		float LaunchKmh = 0.f;
		float PeakCm = 0.f;
		float SpinRpm = 0.f;
		FString Kicker;
	};
	FShotTrack Shot;
	double StallSeconds = 0.0;
	bool bStallReported = false;
	void StartShot(AActor* Kicker);
	void FinishShot(const TCHAR* Reason);
	void CheckStall(const FVector& PrevCm, float DeltaTime);
	TArray<FDebugContact> RecentContacts;

	void SyncParams();
	void GatherCapsules(float DeltaTime);
	void SweepWorld(const FVector& FromM);
	bool FirstBlockingHit(const FVector& Start, const FVector& End, float SphereRadius, bool bSweep, FHitResult& OutHit) const;
	void UpdateGroundHeight();
	void DispatchContacts();
	void ApplyToActor(float DeltaTime);
	void WriteNetState();
	void DrawDebug(int32 Level) const;
	double Now() const;
	void MarkKicked(AActor* Kicker);
};
